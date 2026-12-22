import time
from collections.abc import Mapping
from datetime import datetime, timedelta

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.crud.ak_page import AkPageRepository
from app.crud.algoritme_version import AlgoritmeVersionRepository
from app.db.database import SessionLocal
from app.domain.enums import BrokenLinkSource
from app.infrastructure.linkcheck import check_links, extract_links, find_links, site_base_url
from app.models.dashboard_models.broken_links import BrokenLinks
from app.schemas.algoritme_version import AlgoritmeVersionDB
from app.schemas.misc import Language
from etl.logger import get_logger

logger = get_logger(__name__)

AlgorithmLinks = list[tuple[AlgoritmeVersionDB, list[str]]]
PageLinks = list[tuple[str, str, list[str]]]


def delete_old_records(db: Session):
    cutoff = datetime.now() - timedelta(days=90)
    db.execute(delete(BrokenLinks).where(BrokenLinks.create_dt < cutoff))
    db.commit()


def get_batch_number(db: Session) -> int:
    stmt = select(func.coalesce(func.max(BrokenLinks.batch) + 1, 1))
    return db.scalar(stmt) or 1


def algorithm_links(lang: Language) -> AlgorithmLinks:
    with SessionLocal() as db:
        algorithms = AlgoritmeVersionRepository(db).get_published_by_lang(lang)
    base_url = site_base_url()
    return [(algo, find_links(algo.model_dump(), base_url)) for algo in algorithms]


def page_links() -> PageLinks:
    with SessionLocal() as db:
        pages = AkPageRepository(db).get_published_bodies()
    base_url = site_base_url()
    return [
        (path, title, extract_links(body_html, f"{base_url}/nl/algoritmekader{path}"))
        for path, title, body_html in pages
    ]


def _broken(links: list[str], broken: Mapping[str, int | None]) -> list[list]:
    return [[url, broken[url]] for url in links if url in broken]


def algorithm_rows(
    items: AlgorithmLinks, broken: Mapping[str, int | None], lang: Language, batch: int
) -> list[BrokenLinks]:
    return [
        BrokenLinks(
            lars=algo.lars,
            name=algo.name,
            organisation=algo.organization,
            batch=batch,
            broken_links=found,
            language=lang,
            source=BrokenLinkSource.algoritmeregister,
        )
        for algo, links in items
        if (found := _broken(links, broken))
    ]


def page_rows(items: PageLinks, broken: Mapping[str, int | None], batch: int) -> list[BrokenLinks]:
    return [
        BrokenLinks(
            name=title,
            ak_path=path,
            batch=batch,
            broken_links=found,
            language=Language.NLD,
            source=BrokenLinkSource.algoritmekader,
        )
        for path, title, links in items
        if (found := _broken(links, broken))
    ]


def _save(rows: list[BrokenLinks]) -> None:
    if not rows:
        return
    with SessionLocal() as db:
        db.add_all(rows)
        db.commit()


def main():
    """Collects every link first and checks each unique URL once.

    No DB connection is held while checking: the slow HTTP calls run with the
    pool released, and the rows are written in short-lived sessions. Holding a
    connection open across the checks is what caused the idle connection to be
    dropped by the network path / pgbouncer idle_transaction_timeout ("SSL
    connection has been closed unexpectedly") on commit.
    """
    with SessionLocal() as db:
        delete_old_records(db)
        batch = get_batch_number(db)

    algorithms = {lang: algorithm_links(lang) for lang in Language}
    pages = page_links()
    urls = [url for items in algorithms.values() for _, links in items for url in links]
    urls += [url for _, _, links in pages for url in links]

    started = time.monotonic()
    broken = check_links(urls)
    logger.info(
        "Checked %d unique links in %.0f s, %d broken",
        len(set(urls)),
        time.monotonic() - started,
        len(broken),
    )

    for lang, items in algorithms.items():
        _save(algorithm_rows(items, broken, lang, batch))
    _save(page_rows(pages, broken, batch))


if __name__ == "__main__":
    main()
