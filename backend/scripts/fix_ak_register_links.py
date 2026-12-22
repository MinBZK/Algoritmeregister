# Run (from backend/):
#   uv run python -m scripts.fix_ak_register_links         # dry-run, stdout only
#   uv run python -m scripts.fix_ak_register_links -d F    # apply: new revision + publish per page
#
# Rewrites Algoritmekader links of the outdated form
#   https://algoritmes.overheid.nl/nl/algoritme/<slug>/<lars>[#anchor]
# to the canonical path from frontend/app/utils/canonical-path.ts. The route
# reads the second-to-last segment as the lars code, so the old form 404s.
# See the internal design notes §1.
import argparse
import asyncio
import re
from dataclasses import dataclass

from fastapi import BackgroundTasks, HTTPException
from sqlalchemy import desc, select
from sqlalchemy.orm import Session, selectinload

from app import models
from app.controllers import ak_page as ak_page_controller
from app.crud.ak_page import AkPageRepository
from app.crud.organisation import OrganisationRepository
from app.db.database import SessionLocal
from app.middleware.authorisation.schemas import State
from app.schemas.ak_content import AkPublishIn, AkRevisionSaveIn
from app.schemas.misc import Language

EDITED_BY = "ICTU DevOps"
EDIT_COMMENT = "Verouderde registerlinks omgezet naar de canonieke URL"
URL_BASE = "https://algoritmes.overheid.nl/nl/algoritme/"

OLD_LINK_RE = re.compile(
    r"(?P<prefix>https?://algoritmes\.overheid\.nl/nl)/algoritme/"
    r"(?P<old_slug>[a-z0-9-]+)/(?P<lars>\d{8})"
    r"(?P<anchor>#[A-Za-z0-9_-]+)?"
    r"(?=[\s)\]\"'<>]|$)"
)


def frontend_slugify(value: str) -> str:
    """Byte-for-byte port of `slugify` in canonical-path.ts; any difference
    and the redirect middleware 302s the rewritten link anyway."""
    value = re.sub(r"[^a-zA-Z0-9 ]", "", value.lower())
    value = value.replace("  ", "-").replace(" ", "-")
    return value.rstrip("-")


@dataclass
class Resolved:
    path: str | None
    reason: str = ""


def resolve_lars(db: Session, lars: str, cache: dict[str, Resolved]) -> Resolved:
    if lars in cache:
        return cache[lars]

    # Same lookup as GET /algoritme/{lars}/{language}, which the page renders from.
    version = (
        db.execute(
            select(models.AlgoritmeVersion)
            .join(models.Algoritme)
            .where(
                models.Algoritme.lars == lars,
                models.AlgoritmeVersion.state == State.PUBLISHED,
                models.AlgoritmeVersion.language == Language.NLD,
            )
            .order_by(desc(models.AlgoritmeVersion.create_dt))
            .options(
                selectinload(models.AlgoritmeVersion.algoritme).selectinload(
                    models.Algoritme.organisation
                )
            )
        )
        .scalars()
        .first()
    )
    if version is None:
        result = Resolved(None, "no published NL version for this lars")
    else:
        org_id = version.algoritme.organisation.org_id
        hierarchy = OrganisationRepository(db).get_hierarchy_paths([org_id]).get(org_id, "")
        prefix = f"{hierarchy}/" if hierarchy else ""
        result = Resolved(f"/algoritme/{prefix}{org_id}/{lars}/{frontend_slugify(version.name)}")

    cache[lars] = result
    return result


def rewrite_body(
    db: Session, body: str, cache: dict[str, Resolved]
) -> tuple[str, list[tuple[str, str | None, str]]]:
    """Returns the new body and, per link found, (lars, new URL or None, reason)."""
    changes: list[tuple[str, str | None, str]] = []

    def replace(match: re.Match) -> str:
        resolved = resolve_lars(db, match["lars"], cache)
        if resolved.path is None:
            changes.append((match["lars"], None, resolved.reason))
            return match[0]
        new = f"{match['prefix']}{resolved.path}{match['anchor'] or ''}"
        changes.append((match["lars"], new, ""))
        return new

    return OLD_LINK_RE.sub(replace, body), changes


def print_table(headers: list[str], rows: list[list[str]]) -> None:
    widths = [max(len(str(cell)) for cell in column) for column in zip(headers, *rows, strict=True)]

    def line(cells: list[str]) -> str:
        return " | ".join(str(cell).ljust(width) for cell, width in zip(cells, widths, strict=True))

    print(line(headers))
    print("-+-".join("-" * width for width in widths))
    for row in rows:
        print(line(row))


def main() -> None:
    parser = argparse.ArgumentParser(description="Fix outdated register links in AK pages")
    parser.add_argument(
        "-d",
        "--dry-run",
        default="T",
        choices=["T", "F"],
        help="Dry-run? T=True, F=False",
    )
    args = parser.parse_args()
    dry_run = args.dry_run.upper() == "T"

    background_tasks = BackgroundTasks()
    cache: dict[str, Resolved] = {}
    rows: list[list[str]] = []
    updated_pages = 0

    with SessionLocal() as db:
        repo = AkPageRepository(db)
        page_ids = db.scalars(select(models.AkPage.id).order_by(models.AkPage.path)).all()

        for page_id in page_ids:
            page = repo.get_page_for_editing(page_id)
            latest = page.latest_revision if page else None
            if page is None or latest is None or not latest.body:
                continue

            new_body, changes = rewrite_body(db, latest.body, cache)
            if not changes:
                continue

            # Publishing the latest revision would also push an editor's unfinished
            # draft live, so those pages are left for a human.
            if page.published_revision_number is None:
                page_status = "SKIPPED: never published"
            elif page.published_revision_number != latest.revision_number:
                page_status = "SKIPPED: has an unpublished draft"
            elif dry_run:
                page_status = "to update"
            else:
                page_status = "updated"
                try:
                    revision = ak_page_controller.save_revision(
                        db,
                        page.id,
                        AkRevisionSaveIn(
                            title=latest.title,
                            summary=latest.summary,
                            toelichting=latest.toelichting,
                            body=new_body,
                            edit_comment=EDIT_COMMENT,
                            base_revision_number=latest.revision_number,
                        ),
                        edited_by=EDITED_BY,
                    )
                    ak_page_controller.publish_revision(
                        db,
                        page.id,
                        AkPublishIn(revision_id=revision.id),
                        background_tasks,
                        edited_by=EDITED_BY,
                    )
                except HTTPException as exc:
                    db.rollback()
                    page_status = f"FAILED: {exc.detail}"

            if page_status in ("to update", "updated"):
                updated_pages += 1

            for lars, new, reason in changes:
                if new is None:
                    rows.append([page.path, lars, "-", f"NOT RESOLVED: {reason}"])
                else:
                    rows.append([page.path, lars, new.removeprefix(URL_BASE), page_status])

    if not dry_run:
        asyncio.run(background_tasks())

    print()
    print_table(
        ["#", "Page", "Lars", f"New URL (after {URL_BASE})", "Status"],
        [[str(number), *row] for number, row in enumerate(rows, start=1)],
    )

    rewritten = sum(1 for row in rows if row[3] in ("to update", "updated"))
    print("\n--- Summary ---")
    print(f"Mode: {'DRY-RUN (nothing written)' if dry_run else 'APPLIED'}")
    print(f"Links {'to rewrite' if dry_run else 'rewritten'}: {rewritten} of {len(rows)}")
    print(f"Pages {'to update' if dry_run else 'updated and published'}: {updated_pages}")


if __name__ == "__main__":
    main()
