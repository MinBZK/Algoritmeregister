"""Imports the legacy text_loader system's static-content JSON into ar_content_group/field/revision
(brok 4.4 / D3, "AR static content"). See
the internal design notes, "Scoping 4.4" for the full design.

**v1 is Dutch-only by default** (``--languages nl``) — the CMS built on top of
this only manages ``nl``, and ``en``/``fy``/``pap`` were dropped from
``StaticContentJson`` entirely (commit ``eef0ab9a``): Dutch-only is the
permanent end state for AR text, not a migration step. Importing en/fy/pap
has no consumer.

**Source file:**
1. An explicit path given as the first positional argument.
2. ``static_content_path_default`` otherwise — the checked-in fallback.
   The legacy text_loader system is fully decommissioned (brok 5.3): there
   is no PVC-mounted ``static_content_pub.json`` to fall back to anymore.

**Recommended for a real, one-time run**: point this at a manually-pulled
copy of the actual production JSON (from wherever the last export was
saved before the legacy text_loader system was decommissioned), not the checked-in
``static_content_default.json`` — that fallback file has been observed to
diverge substantially from what was actually live (36% of Dutch fields
differed, in one comparison against a real production export).

For every (language in --languages) -> group -> field -> html in the source:
  1. ``ArContentRepository.get_group_by_key(group)`` or ``add()`` if missing.
  2. ``get_field(group_id, field_key, language)`` or ``add_field()`` if
     missing — ``is_html`` is filled from
     ``app.domain.ar_content.is_rich_field()``.
  3. Sanitize the value the same way the CMS save endpoint would
     (``is_rich_field()`` -> ``sanitize_html()``/``strip_html()``), and log a
     warning when sanitizing a *rich* field actually changed something —
     a cheap, built-in signal that ``AR_CONTENT_ALLOWED_TAGS``/
     ``AR_CONTENT_SAFE_ATTRS`` may be missing something real, surfaced here
     instead of silently losing content the first time an editor re-saves.
  4. Skip writing a new revision if the latest existing revision's body is
     already identical to the sanitized value — idempotent re-runs write
     nothing.
  5. Otherwise ``add_revision()`` + ``publish_revision()`` immediately —
     this is already-live content, same reasoning as the immediate-publish
     the AK page tree was migrated with.

**Known, accepted limitation.** The legacy text_loader system's own
``Content`` table kept one row per (field, language) save — a real edit
history — but the JSON push contract only ever exposes the latest value per
(field, language, status). This import therefore creates exactly ONE
revision per field on a fresh database, not that system's full history —
consistent with how the AK migration did not carry over git/MkDocs history
either.

**Papiaments.** The real production export has every ``pap`` field as an
empty string — a suspected spelling bug in the legacy text_loader system's
own language-matching code (see the plan doc's writeup of that system's
internals), not a migration defect. This script imports whatever the source
has, including empty ``pap`` values, without special-casing them.

⚠️ **SAFE TO RE-RUN ONLY BEFORE THE CMS HAS REAL EDITORIAL HISTORY.** Unlike
``ak_page``, ``ar_content_*`` has no ``cms_owned``-equivalent
flag — a later re-run of this script WILL overwrite and republish any content
an editor has since changed via the CMS, with no protection. Run this once as
part of the initial cutover (per language set), then treat it as retired for
that language.

Run (from backend/):
    uv run python -m scripts.import_ar_content
    uv run python -m scripts.import_ar_content path/to/override.json
    uv run python -m scripts.import_ar_content --languages nl,en,fy,pap
"""

import argparse
import json

from app import schemas
from app.core.settings import StaticContentSettings
from app.crud.ar_content import ArContentRepository
from app.db.database import SessionLocal
from app.domain.ar_content import AR_CONTENT_ALLOWED_TAGS, AR_CONTENT_SAFE_ATTRS, is_rich_field
from app.utils.html import sanitize_html, strip_html
from etl.logger import get_logger

logger = get_logger(__name__)

_static_content_settings = StaticContentSettings()


def _resolve_source_path(override: str | None) -> str:
    return override or _static_content_settings.static_content_path_default


def _sanitize(body: str, is_html: bool) -> str:
    if is_html:
        return sanitize_html(body, AR_CONTENT_ALLOWED_TAGS, AR_CONTENT_SAFE_ATTRS)
    return strip_html(body)


def import_content(session, source_path: str, languages: list[str]) -> dict[str, int]:
    with open(source_path, encoding="utf-8") as file:
        content: dict[str, dict[str, dict[str, str]]] = json.load(file)

    repo = ArContentRepository(session)
    stats = {
        "groups_created": 0,
        "fields_created": 0,
        "revisions_written": 0,
        "revisions_unchanged": 0,
        "sanitize_warnings": 0,
    }

    for language in languages:
        groups = content.get(language)
        if groups is None:
            logger.warning("Language %r not present in %s, skipping", language, source_path)
            continue

        for group_key, fields in groups.items():
            group = repo.get_group_by_key(group_key)
            if group is None:
                group = repo.add(schemas.ArContentGroupIn(group_key=group_key))
                stats["groups_created"] += 1

            for field_key, raw_body in fields.items():
                is_html = is_rich_field(group_key, field_key)
                field = repo.get_field(group.id, field_key, language)
                if field is None:
                    field = repo.add_field(
                        schemas.ArContentFieldIn(
                            group_id=group.id,
                            field_key=field_key,
                            language=language,
                            is_html=is_html,
                        )
                    )
                    stats["fields_created"] += 1

                sanitized = _sanitize(raw_body or "", is_html)
                if is_html and sanitized != (raw_body or ""):
                    stats["sanitize_warnings"] += 1
                    logger.warning(
                        "Sanitizing changed %r/%r/%s -- allowlist may be missing something "
                        "real (before: %d chars, after: %d chars)",
                        group_key,
                        field_key,
                        language,
                        len(raw_body or ""),
                        len(sanitized),
                    )

                latest = repo.get_latest_revision(field.id)
                if latest is not None and latest.body == sanitized:
                    stats["revisions_unchanged"] += 1
                    continue

                revision = repo.add_revision(field.id, sanitized, edited_by="import_text_loader")
                repo.publish_revision(field.id, revision.id)
                stats["revisions_written"] += 1

    return stats


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "source",
        nargs="?",
        default=None,
        help="Path to a static-content JSON file. Defaults to static_content_path_default.",
    )
    parser.add_argument(
        "--languages",
        default="nl",
        help="Comma-separated language codes to import (default: nl).",
    )
    args = parser.parse_args()

    languages = [lang.strip() for lang in args.languages.split(",") if lang.strip()]
    source_path = _resolve_source_path(args.source)
    logger.info("Importing AR content from %s (languages: %s)", source_path, languages)

    session = SessionLocal()
    try:
        stats = import_content(session, source_path, languages)
        session.commit()
        logger.info(
            "Finished import: %d groups created, %d fields created, "
            "%d revisions written, %d revisions unchanged, %d sanitize warnings",
            stats["groups_created"],
            stats["fields_created"],
            stats["revisions_written"],
            stats["revisions_unchanged"],
            stats["sanitize_warnings"],
        )
    finally:
        session.close()


if __name__ == "__main__":
    main()
