"""The woordenlijst tooltips in published AK pages.

The ``abbr`` extension bakes each term's definition into ``body_html`` at
render time, so a glossary edit has to re-render the pages that use the term.
The CMS runs that in a child process after every save
(``etl/jobs/refresh_glossary_markup.py``), so this module keeps its imports to
the repository and the renderer: the whole ``app.controllers`` package takes
~14 s to import.
"""

import re
import subprocess
import sys
import threading
from collections.abc import Iterable, Sequence
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.orm import Session

from app.crud.ak_page import AkPageRepository
from app.infrastructure.rendering.ak_markdown import render_ak_markdown
from app.utils.logger import get_logger

logger = get_logger(__name__)

_LOCK_KEY = 1257
_BACKEND_DIR = Path(__file__).resolve().parents[2]
_TIMEOUT_S = 30 * 60


def glossary_snippet(repo: AkPageRepository) -> str:
    """Rebuild the abbreviation block the renderer appends, from the database.

    ``ak_glossary_term`` is the source of truth for the terms. Without this,
    publishing from the CMS would quietly drop every ``<abbr>`` tooltip on the
    page.
    """
    return "\n".join(f"*[{term.term}]: {term.definition}" for term in repo.get_glossary_terms())


def term_pattern(terms: Sequence[str]) -> re.Pattern[str]:
    """Whole words, case-sensitive: the same rule the ``abbr`` extension uses
    to decide where a tooltip goes.
    """
    return re.compile(r"\b(?:" + "|".join(re.escape(term) for term in terms) + r")\b")


def refresh_glossary_markup(db: Session, only_terms: Sequence[str] | None = None) -> int:
    """Re-render published pages with the current woordenlijst, so the term
    tooltips follow a glossary edit without republishing each page.

    With ``only_terms`` only the pages whose text contains one of them are
    re-rendered -- a single edit then takes seconds instead of minutes (the
    ``abbr`` extension costs ~0.3 s per page). Without it every page is, which
    is what the nightly cron does as a safety net. The advisory lock makes runs
    from replicas and the cron go one after another; each reads the glossary
    only once it holds the lock, so the newest edit always wins. Returns how
    many pages changed.
    """
    db.execute(text("SELECT pg_advisory_xact_lock(:key)"), {"key": _LOCK_KEY})
    repo = AkPageRepository(db)
    snippet = glossary_snippet(repo)
    pattern = term_pattern(only_terms) if only_terms else None
    changed = 0
    for revision_id, body, body_html in repo.get_published_revision_bodies():
        if pattern is not None and not pattern.search(body or ""):
            continue
        html = render_ak_markdown(body or "", glossary_snippet=snippet)
        if html != body_html:
            repo.set_body_html(revision_id, html)
            changed += 1
    db.commit()
    return changed


class _RefreshQueue:
    """One refresh process at a time per web process. Terms saved while one
    runs are collected and handled together by the next run, instead of every
    save starting a process that then waits for the lock.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._pending: dict[str, None] = {}
        self._running = False

    def add(self, terms: Iterable[str]) -> bool:
        """Queue the terms; True when the caller has to run the refreshes."""
        with self._lock:
            self._pending.update(dict.fromkeys(terms))
            if self._running:
                return False
            self._running = True
            return True

    def take(self) -> list[str]:
        """The next batch; empty (and the queue idle again) when done."""
        with self._lock:
            batch = list(self._pending)
            self._pending.clear()
            self._running = bool(batch)
            return batch


_queue = _RefreshQueue()


def run_glossary_refresh(terms: Sequence[str]) -> None:
    """Re-render in a separate process. The ``abbr`` rendering holds Python's
    GIL, so inside the web process it made every other request ~0.2 s slower
    for as long as it ran. This thread only waits for the child.
    """
    if not _queue.add(terms):
        return
    while batch := _queue.take():
        _run_refresh_process(batch)


def _run_refresh_process(terms: list[str]) -> None:
    command = [
        sys.executable,
        "-m",
        "etl.jobs.refresh_glossary_markup",
        *(f"--term={term}" for term in terms),
    ]
    try:
        result = subprocess.run(  # noqa: S603
            command,
            cwd=_BACKEND_DIR,
            capture_output=True,
            text=True,
            timeout=_TIMEOUT_S,
            check=False,
        )
    except subprocess.TimeoutExpired:
        logger.error("Woordenlijst-markering: verversen duurde te lang en is afgebroken")
        return
    except OSError:
        logger.exception("Woordenlijst-markering: het proces kon niet worden gestart")
        return
    if result.returncode != 0:
        logger.error("Woordenlijst-markering verversen mislukt: %s", result.stderr[-2000:])
