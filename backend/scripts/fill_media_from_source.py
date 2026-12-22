"""Copies the files the local ``ak_asset`` table lists from a deployment into
local object storage.

``make pg_restore`` brings the ``ak_asset`` rows but not the files: those live
in that environment's MinIO, so ``/api/media`` answers 404 locally. This reads
them back through the public ``/api/media/{key}`` route, which needs no access
to the cluster or its bucket. Objects already present are left alone, so a
re-run only fetches what is still missing.

Run (from backend/):
    uv run python -m scripts.fill_media_from_source
    uv run python -m scripts.fill_media_from_source --source https://other.deployment
"""

import argparse
from collections.abc import Iterable

import httpx
from sqlalchemy import select

from app import models
from app.db.database import SessionLocal
from app.infrastructure.storage import ObjectStorage, get_object_storage
from app.services.ak_asset import public_url_for
from etl.logger import get_logger

logger = get_logger(__name__)

DEFAULT_SOURCE = "https://algoritmes.overheid.nl"


def fill_media(
    assets: Iterable[tuple[str, str]],
    storage: ObjectStorage,
    client: httpx.Client,
    source: str,
) -> dict[str, int]:
    stats = dict.fromkeys(("present", "copied", "failed"), 0)
    for storage_key, mime_type in assets:
        if storage.exists(storage_key):
            stats["present"] += 1
            continue

        url = source.rstrip("/") + public_url_for(storage_key)
        try:
            response = client.get(url)
            response.raise_for_status()
        except httpx.HTTPError as error:
            logger.warning("Could not fetch %s: %s", url, error)
            stats["failed"] += 1
            continue

        storage.put(storage_key, response.content, mime_type=mime_type)
        stats["copied"] += 1
    return stats


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source",
        default=DEFAULT_SOURCE,
        help=f"Deployment to copy from (default: {DEFAULT_SOURCE}).",
    )
    args = parser.parse_args()

    session = SessionLocal()
    try:
        assets = session.execute(
            select(models.AkAsset.storage_key, models.AkAsset.mime_type).order_by(
                models.AkAsset.storage_key
            )
        ).all()
    finally:
        session.close()

    logger.info("Copying %d media file(s) from %s", len(assets), args.source)
    with httpx.Client(timeout=60) as client:
        stats = fill_media(
            ((row.storage_key, row.mime_type) for row in assets),
            get_object_storage(),
            client,
            args.source,
        )
    logger.info("Finished: %s", ", ".join(f"{value} {key}" for key, value in stats.items()))
    if stats["failed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
