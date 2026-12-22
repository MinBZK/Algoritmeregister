import argparse

from app.services.ak_glossary_markup import refresh_glossary_markup
from app.db.database import SessionLocal
from app.utils.logger import get_logger

# python -m etl.jobs.refresh_glossary_markup [--term=<begrip> ...]

# Re-renders published AK pages with the current woordenlijst, so the hover
# tooltips follow a glossary edit. With --term only the pages mentioning those
# terms (the CMS starts it that way after a save); without, every page (the
# nightly safety net in etl/cron_job.py).

logger = get_logger(__name__)


def main(terms: list[str] | None = None) -> None:
    with SessionLocal() as db:
        changed = refresh_glossary_markup(db, only_terms=terms or None)
    scope = ", ".join(terms) if terms else "alle pagina's"
    logger.info(f"Woordenlijst-markering bijgewerkt op {changed} pagina('s) ({scope})")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Ververs de woordenlijst-markering")
    parser.add_argument("--term", action="append", default=[])
    main(parser.parse_args().term)
