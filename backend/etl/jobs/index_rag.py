import argparse
import asyncio

from sqlalchemy import text

from app.crud.rag_chunk import RagChunkRepository
from app.db.database import SessionLocal, engine
from app.services.rag import indexer
from etl.logger import get_logger

logger = get_logger(__name__)

SOURCES = indexer.SOURCES


def _ids(source: str) -> list:
    with SessionLocal() as session:
        return indexer.source_ids(session, source)


_JOBS = {
    "ak_page": indexer.index_page,
    "ak_glossary": indexer.index_glossary,
    "publication": indexer.index_publication,
    "organisation": indexer.index_organisation,
    "ar_content": indexer.index_ar_content,
}


async def _rebuild_source(source: str) -> int:
    if source == "sjabloon":
        return await indexer.index_sjablonen()
    total = 0
    ids = _ids(source)
    for position, identifier in enumerate(ids, start=1):
        try:
            total += await _JOBS[source](identifier)
        except Exception:
            logger.exception("Indexing %s %s failed", source, identifier)
        if position % 25 == 0:
            logger.info("%s: %s / %s", source, position, len(ids))
    return total


def _empty_sources() -> list[str]:
    with SessionLocal() as session:
        repo = RagChunkRepository(session)
        return [source for source in SOURCES if not repo.has_any(source)]


def _rebuild_vector_index() -> None:
    """Na een herbouw vond de HNSW-index de dichtstbijzijnde chunks niet meer; VACUUM
    hielp niet. CONCURRENTLY mag niet in een transactie."""
    with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as connection:
        connection.execute(text("REINDEX INDEX CONCURRENTLY rag_chunk_embedding_idx"))


async def _rebuild_all(targets: list[str]) -> dict[str, int]:
    return {target: await _rebuild_source(target) for target in targets}


def main(index_all: bool = False, source: str | None = None) -> dict[str, int]:
    if source:
        targets = [source]
    elif index_all:
        targets = list(SOURCES)
    else:
        targets = _empty_sources()
    # Eén asyncio.run() voor alle targets: get_bigo_client() is @functools.cache'd,
    # dus zijn httpx.AsyncClient blijft aan de eventloop van de EERSTE asyncio.run()
    # gebonden -- een run() per target sluit die loop en breekt de gecachte client.
    result = asyncio.run(_rebuild_all(targets))
    logger.info("RAG index rebuilt: %s", result)
    if targets:
        _rebuild_vector_index()
        logger.info("Vector index rebuilt")
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Rebuild the RAG index.")
    parser.add_argument("--all", action="store_true", help="Re-index every source.")
    parser.add_argument("--source", choices=SOURCES, help="Re-index one source type.")
    args = parser.parse_args()
    main(index_all=args.all, source=args.source)
