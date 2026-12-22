"""Run (from backend/):
uv run python -m scripts.import_ak_content [export.json] [--assets-dir DIR]
"""

import argparse
import datetime
import json
from pathlib import Path

from sqlalchemy import func, select

from app import models, schemas
from app.crud.ak_page import AkPageRepository
from app.db.database import SessionLocal
from app.infrastructure.rendering.ak_markdown import sanitize_ak_html
from app.infrastructure.storage import ObjectStorage, get_object_storage
from etl.logger import get_logger

logger = get_logger(__name__)

DEFAULT_SOURCE = "app/data/ak_export.json"
DEFAULT_ASSETS_DIR = "app/data/ak_assets"
EDITED_BY = "import_ak_content"


class AkContentPresentError(RuntimeError):
    pass


def ak_content_present(session) -> bool:
    return any(
        session.scalar(select(func.count()).select_from(model)) > 0
        for model in (models.AkPage, models.AkTaxonomyTerm, models.AkGlossaryTerm, models.AkAsset)
    )


def _asset_file(assets_dir: Path, storage_key: str) -> Path | None:
    root = assets_dir.resolve()
    candidate = (root / storage_key).resolve()
    if not candidate.is_relative_to(root):
        logger.warning("Asset key %r escapes the assets directory, skipping", storage_key)
        return None
    return candidate


def _load_pages(
    repo: AkPageRepository, export: schemas.AkExport, stats: dict[str, int]
) -> dict[str, int]:
    page_ids: dict[str, int] = {}
    now = datetime.datetime.now(datetime.UTC)

    for item in sorted(export.pages, key=lambda page: page.path.count("/")):
        parent_id = page_ids.get(item.parent_path) if item.parent_path else None
        if item.parent_path and parent_id is None:
            logger.warning("Parent %r of %r not in export, skipping", item.parent_path, item.path)
            continue

        page = repo.add(
            schemas.AkPageIn(
                parent_id=parent_id,
                page_type=item.page_type,
                slug=item.slug,
                position=item.position,
                urn=item.urn,
                in_navigation=item.in_navigation,
                hide_navigation=item.hide_navigation,
                hide_toc=item.hide_toc,
                hide_path=item.hide_path,
                allow_excel_export=item.allow_excel_export,
                external_url=item.external_url,
            )
        )
        page_ids[item.path] = page.id
        stats["pages"] += 1
        if item.cms_owned:
            repo.mark_cms_owned(page.id)

        if item.revision is not None:
            revision, _ = repo.upsert_revision_if_changed(
                page.id,
                schemas.AkPageRevisionUpdatable(
                    **item.revision.model_dump(exclude={"body_html"}),
                    body_html=item.revision.body_html and sanitize_ak_html(item.revision.body_html),
                    rendered_dt=now,
                ),
                edited_by=EDITED_BY,
            )
            repo.publish_page(page.id, revision.id)
            stats["published"] += 1

        for source in item.sources:
            repo.add_source(page.id, source.source_key, source.source_value)
        for exception in item.exceptions:
            repo.add_exception(page.id, exception.position, exception.expression)

    return page_ids


def _load_taxonomy(
    repo: AkPageRepository,
    export: schemas.AkExport,
    page_ids: dict[str, int],
    stats: dict[str, int],
) -> None:
    term_ids: dict[tuple, int] = {}
    for item in export.taxonomy_terms:
        term = repo.add_term(
            schemas.AkTaxonomyTermIn(
                taxonomy_type=item.taxonomy_type,
                slug=item.slug,
                label=item.label,
                position=item.position,
                page_id=page_ids.get(item.page_path) if item.page_path else None,
            )
        )
        term_ids[(item.taxonomy_type, item.slug)] = term.id
        stats["terms"] += 1

    for item in export.pages:
        page_id = page_ids.get(item.path)
        if page_id is None:
            continue
        for ref in item.terms:
            term_id = term_ids.get((ref.taxonomy_type, ref.slug))
            if term_id is not None:
                repo.assign_term(page_id, term_id)
                stats["term_assignments"] += 1


def _load_links(
    repo: AkPageRepository,
    export: schemas.AkExport,
    page_ids: dict[str, int],
    stats: dict[str, int],
) -> None:
    for item in export.relations:
        from_id, to_id = page_ids.get(item.from_path), page_ids.get(item.to_path)
        if from_id is not None and to_id is not None:
            repo.add_relation(from_id, to_id, item.relation_type)
            stats["relations"] += 1

    for item in export.redirects:
        page_id = page_ids.get(item.page_path)
        if page_id is not None:
            repo.add_redirect(item.old_path, page_id, item.reason)
            stats["redirects"] += 1


def _load_assets(
    repo: AkPageRepository,
    storage: ObjectStorage,
    export: schemas.AkExport,
    assets_dir: Path,
    stats: dict[str, int],
) -> None:
    for item in export.assets:
        file = _asset_file(assets_dir, item.storage_key)
        if file is None or not file.is_file():
            logger.warning("No file for asset %r in %s, skipping", item.storage_key, assets_dir)
            stats["assets_missing"] += 1
            continue

        storage.put(item.storage_key, file.read_bytes(), mime_type=item.mime_type)
        repo.add_asset(schemas.AkAssetIn(**item.model_dump(), uploaded_by=EDITED_BY))
        stats["assets"] += 1


def load_content(
    session,
    export: schemas.AkExport,
    assets_dir: str,
    storage: ObjectStorage | None = None,
) -> dict[str, int]:
    repo = AkPageRepository(session)
    stats = dict.fromkeys(
        (
            "glossary",
            "pages",
            "published",
            "terms",
            "term_assignments",
            "relations",
            "redirects",
            "assets",
            "assets_missing",
        ),
        0,
    )

    for item in export.glossary:
        repo.add_glossary_term(item.term, item.definition)
        stats["glossary"] += 1

    page_ids = _load_pages(repo, export, stats)
    _load_taxonomy(repo, export, page_ids, stats)
    _load_links(repo, export, page_ids, stats)
    if export.assets:
        _load_assets(repo, storage or get_object_storage(), export, Path(assets_dir), stats)

    return stats


def import_content(
    session,
    source_path: str,
    assets_dir: str,
    storage: ObjectStorage | None = None,
) -> dict[str, int]:
    with open(source_path, encoding="utf-8") as file:
        export = schemas.AkExport.model_validate(json.load(file))

    if ak_content_present(session):
        raise AkContentPresentError(
            "The database already contains Algoritmekader content; "
            "this importer only seeds an empty one. Nothing was changed."
        )
    return load_content(session, export, assets_dir, storage)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "source",
        nargs="?",
        default=DEFAULT_SOURCE,
        help=f"Path to an Algoritmekader export JSON file (default: {DEFAULT_SOURCE}).",
    )
    parser.add_argument(
        "--assets-dir",
        default=DEFAULT_ASSETS_DIR,
        help=f"Directory holding the exported images by storage key (default: {DEFAULT_ASSETS_DIR}).",
    )
    args = parser.parse_args()
    logger.info("Importing Algoritmekader from %s (assets: %s)", args.source, args.assets_dir)

    session = SessionLocal()
    try:
        try:
            stats = import_content(session, args.source, args.assets_dir)
        except AkContentPresentError as error:
            logger.error("%s", error)
            raise SystemExit(1) from error
        session.commit()
        logger.info(
            "Finished import: %s", ", ".join(f"{value} {key}" for key, value in stats.items())
        )
    finally:
        session.close()


if __name__ == "__main__":
    main()
