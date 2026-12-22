from contextlib import nullcontext
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock, patch

from app.domain.enums import BrokenLinkSource
from app.schemas.misc import Language
from etl.jobs import broken_link_reporter as reporter

BASE = "https://algoritmes.overheid.nl"
DEAD = "https://dood.example/x"


def _algorithm(lars: str, **fields) -> Any:
    return SimpleNamespace(
        lars=lars, name=f"algo {lars}", organization="org", model_dump=lambda: fields
    )


def test_page_links_resolve_against_the_page():
    repo = MagicMock()
    repo.get_published_bodies.return_value = [
        ("/rollen", "Rollen", '<a href="/nl/algoritmekader/weg">x</a><a href="sub">y</a>'),
    ]
    with (
        patch.object(reporter, "SessionLocal", return_value=nullcontext()),
        patch.object(reporter, "AkPageRepository", return_value=repo),
        patch.object(reporter, "site_base_url", return_value=BASE),
    ):
        assert reporter.page_links() == [
            (
                "/rollen",
                "Rollen",
                [f"{BASE}/nl/algoritmekader/weg", f"{BASE}/nl/algoritmekader/sub"],
            )
        ]


def test_algorithm_links_come_from_every_field():
    algo = _algorithm("L1", tekst=f"Zie {DEAD}.", bronnen=[{"link": "https://a.example"}])
    repo = SimpleNamespace(get_published_by_lang=lambda lang: [algo])
    with (
        patch.object(reporter, "SessionLocal", return_value=nullcontext()),
        patch.object(reporter, "AlgoritmeVersionRepository", return_value=repo),
        patch.object(reporter, "site_base_url", return_value=BASE),
    ):
        assert reporter.algorithm_links(Language.NLD) == [(algo, [DEAD, "https://a.example"])]


def test_rows_only_for_algorithms_and_pages_with_broken_links():
    broken = {DEAD: 404}
    algorithms = [(_algorithm("L1"), [DEAD, "https://ok.example"]), (_algorithm("L2"), [])]
    pages = [("/rollen", "Rollen", [DEAD]), ("/heel", "Heel", ["https://ok.example"])]

    [algorithm_row] = reporter.algorithm_rows(algorithms, broken, Language.NLD, batch=7)
    [page_row] = reporter.page_rows(pages, broken, batch=7)

    assert algorithm_row.lars == "L1"
    assert algorithm_row.source == BrokenLinkSource.algoritmeregister
    assert algorithm_row.broken_links == [[DEAD, 404]]
    assert algorithm_row.batch == 7
    assert page_row.source == BrokenLinkSource.algoritmekader
    assert page_row.ak_path == "/rollen"
    assert page_row.name == "Rollen"
    assert page_row.lars is None
    assert page_row.language == Language.NLD
    assert page_row.broken_links == [[DEAD, 404]]


def test_main_checks_all_links_in_one_go():
    algorithms = [(_algorithm("L1"), [DEAD]), (_algorithm("L2"), [DEAD])]
    saved = []
    with (
        patch.object(reporter, "SessionLocal", return_value=nullcontext()),
        patch.object(reporter, "delete_old_records"),
        patch.object(reporter, "get_batch_number", return_value=3),
        patch.object(reporter, "algorithm_links", return_value=algorithms),
        patch.object(reporter, "page_links", return_value=[("/p", "P", [DEAD])]),
        patch.object(reporter, "check_links", return_value={DEAD: None}) as check_links,
        patch.object(reporter, "_save", side_effect=saved.extend),
    ):
        reporter.main()

    check_links.assert_called_once()
    assert set(check_links.call_args.args[0]) == {DEAD}
    per_language = len(Language) * 2
    assert len(saved) == per_language + 1
    assert all(row.batch == 3 for row in saved)
