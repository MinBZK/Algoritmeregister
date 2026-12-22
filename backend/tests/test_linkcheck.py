import asyncio
import ipaddress
import ssl
from unittest.mock import AsyncMock, patch

import httpx
import pytest

from app.core.settings import Settings
from app.infrastructure.linkcheck import checker, guard
from app.infrastructure.linkcheck.extract import extract_links, extract_text_urls, find_links

BASE = "https://algoritmes.overheid.nl"
PAGE = f"{BASE}/nl/algoritmekader/onderwerpen/data"
PUBLIC_IP = "93.184.216.34"
CLOCK_MARGIN = 0.04  # asyncio may end a sleep one clock tick early, ~16 ms on Windows
INTERNAL = {"intern.example": "10.0.0.5", "metadata.example": "169.254.169.254"}


def resolve(host: str) -> list[str]:
    try:
        return [str(ipaddress.ip_address(host))]
    except ValueError:
        return [INTERNAL.get(host, PUBLIC_IP)]


@pytest.fixture(autouse=True)
def fake_network(monkeypatch):
    monkeypatch.setattr(guard, "resolve_host", AsyncMock(side_effect=resolve))
    monkeypatch.setattr(checker, "own_host", lambda: "localhost")
    monkeypatch.setattr(checker, "RETRY_DELAY", 0)
    monkeypatch.setattr(checker, "MIN_HOST_INTERVAL", 0)


def site(request: httpx.Request) -> httpx.Response:
    match request.url.path:
        case "/ok":
            return httpx.Response(200)
        case "/gone":
            return httpx.Response(404)
        case "/moved":
            return httpx.Response(301, headers={"location": "/ok"})
        case "/loop":
            return httpx.Response(302, headers={"location": "/loop"})
        case "/to-internal":
            return httpx.Response(302, headers={"location": "http://intern.example/"})
        case "/hangs":
            raise httpx.ReadTimeout("hangs", request=request)
        case "/disconnects":
            raise httpx.RemoteProtocolError("disconnected", request=request)
    return httpx.Response(500)


def check(urls, handler=site, **kwargs):
    requested: list[httpx.Request] = []

    def record(request):
        requested.append(request)
        return handler(request)

    broken = checker.check_links(urls, transport=httpx.MockTransport(record), **kwargs)
    return broken, [str(request.url) for request in requested], requested


# ---------- extraction --------------------------------------------------------


def test_extract_links_resolves_like_a_browser():
    html = (
        '<a href="/nl/algoritmekader/rollen">a</a>'
        '<a href="https://example.org/?a=1&amp;b=2">b</a>'
        '<img src="/api/ak/x.png">'
        '<img src="//cdn.example.org/x.png">'
        '<a href="documenten/AIG self assessment.pdf">c</a>'
        '<a href="(https://eur-lex.europa.eu/x)">d</a>'
    )

    assert extract_links(html, PAGE) == [
        f"{BASE}/nl/algoritmekader/rollen",
        "https://example.org/?a=1&b=2",
        f"{BASE}/api/ak/x.png",
        "https://cdn.example.org/x.png",
        f"{BASE}/nl/algoritmekader/onderwerpen/documenten/AIG%20self%20assessment.pdf",
        f"{BASE}/nl/algoritmekader/onderwerpen/(https:/eur-lex.europa.eu/x)",
    ]


def test_extract_links_skips_non_http_targets_and_duplicates():
    html = (
        '<a href="#anker">a</a>'
        '<a href="mailto:algoritmes@minbzk.nl">b</a>'
        '<a data-href="/z">c</a>'
        '<a href="/nl/algoritmekader/rollen#een">d</a>'
        '<a href="/nl/algoritmekader/rollen#twee">e</a>'
        '<a href="/nl/algoritmekader/rollen">f</a>'
    )

    assert extract_links(html, PAGE) == [f"{BASE}/nl/algoritmekader/rollen#een"]


def test_text_urls_lose_trailing_punctuation_and_get_a_scheme():
    text = "Zie (https://a.example/x). Of www.b.example, en ['https://c.example/y']"

    assert extract_text_urls(text) == [
        "https://a.example/x",
        "https://www.b.example",
        "https://c.example/y",
    ]


def test_text_urls_are_read_from_the_visible_text_only():
    html = '<p>https://a.example/?x=1&amp;y=2 <a href="https://b.example">lees meer</a></p>'

    assert extract_text_urls(html) == ["https://a.example/?x=1&y=2"]


def test_find_links_walks_nested_values_and_deduplicates():
    value = {
        "tekst": '<a href="https://a.example">https://a.example</a>',
        "lijst": ["https://b.example/x", {"link": '<a href="/relatief">r</a>'}],
        "getal": 5,
        "leeg": None,
    }

    assert find_links(value, BASE) == [
        "https://a.example",
        "https://b.example/x",
        f"{BASE}/relatief",
    ]


@pytest.mark.parametrize(
    ("configured", "expected"),
    [
        ("localhost:3001", "http://localhost:3001"),
        ("localhost:3000/", "http://localhost:3000"),
        ("http://localhost:3001/", "http://localhost:3001"),
        (f"{BASE}/", BASE),
        (f" {BASE} ", BASE),
    ],
)
def test_preview_url_always_has_a_scheme(configured, expected):
    assert Settings(preview_url=configured).preview_url == expected


def test_site_base_url_and_own_host_for_a_local_preview_url_without_scheme():
    with patch.object(guard, "Settings", return_value=Settings(preview_url="localhost:3000")):
        assert guard.site_base_url() == "http://localhost:3000"
        assert guard.own_host() == "localhost"


# ---------- guard -------------------------------------------------------------


@pytest.mark.parametrize(
    "url",
    [
        "http://intern.example/",
        "http://metadata.example/latest/meta-data",
        "http://127.0.0.1/",
        "http://10.1.2.3/",
        "http://[::1]/",
        "http://192.168.1.1/",
        "https://example.org:5432/",
        "ftp://example.org/",
        "http://",
    ],
)
def test_guard_refuses_internal_and_odd_urls(url):
    assert asyncio.run(guard.is_allowed(url, "localhost")) is False


@pytest.mark.parametrize(
    "url",
    ["https://example.org/", "http://example.org:80/x", "http://localhost:3000/nl/algoritme/x"],
)
def test_guard_allows_public_sites_and_our_own(url):
    assert asyncio.run(guard.is_allowed(url, "localhost")) is True


def test_guard_refuses_a_host_that_does_not_resolve(monkeypatch):
    monkeypatch.setattr(guard, "resolve_host", AsyncMock(side_effect=OSError("no such host")))

    assert asyncio.run(guard.is_allowed("https://nergens.example/", "localhost")) is False


# ---------- checking ----------------------------------------------------------


def test_only_broken_links_are_reported_and_one_failure_does_not_stop_the_rest():
    urls = [f"https://a.example/{path}" for path in ("ok", "gone", "hangs", "disconnects", "x")]

    broken, _, _ = check(urls)

    assert broken == {
        "https://a.example/gone": 404,
        "https://a.example/hangs": None,
        "https://a.example/disconnects": None,
        "https://a.example/x": 500,
    }


def test_a_timeout_or_server_error_is_retried_once():
    answers = iter([httpx.Response(503), httpx.Response(200)])

    broken, requested, _ = check(["https://a.example/flaky"], lambda request: next(answers))

    assert broken == {}
    assert len(requested) == 2


def test_a_short_retry_after_is_waited_for_and_retried():
    answers = iter([httpx.Response(429, headers={"retry-after": "0"}), httpx.Response(200)])

    broken, requested, _ = check(["https://a.example/busy"], lambda request: next(answers))

    assert broken == {}
    assert len(requested) == 2


def test_a_long_retry_after_is_not_waited_for():
    broken, requested, _ = check(
        ["https://a.example/busy"],
        lambda request: httpx.Response(429, headers={"retry-after": "3600"}),
    )

    assert broken == {"https://a.example/busy": 429}
    assert len(requested) == 1


@pytest.mark.parametrize(
    ("header", "expected"),
    [
        (None, "default"),
        ("5", 5.0),
        ("-3", 0.0),
        ("31", None),
        ("Wed, 21 Oct 2015 07:28:00 GMT", 0.0),
        ("Fri, 01 Jan 2100 00:00:00 GMT", None),
        ("binnenkort", "default"),
    ],
)
def test_retry_delay(header, expected):
    if expected == "default":
        expected = checker.RETRY_DELAY
    assert checker.retry_delay(header) == expected


def _start_times(
    monkeypatch, urls: list[str], interval: float, handler=lambda request: httpx.Response(200)
) -> dict[str, float]:
    monkeypatch.setattr(checker, "MIN_HOST_INTERVAL", interval)
    started: dict[str, float] = {}

    def record(request):
        started[str(request.url)] = asyncio.get_running_loop().time()
        return handler(request)

    checker.check_links(urls, transport=httpx.MockTransport(record))
    return started


def test_requests_to_one_site_are_spaced_out(monkeypatch):
    started = _start_times(
        monkeypatch, ["https://a.example/1", "https://a.example/2", "https://a.example/3"], 0.1
    )

    times = sorted(started.values())
    assert all(time - times[0] >= turn * 0.1 - CLOCK_MARGIN for turn, time in enumerate(times))


def test_different_sites_are_not_held_up_by_each_other(monkeypatch):
    started = _start_times(monkeypatch, ["https://a.example/1", "https://b.example/1"], 5)

    assert abs(started["https://a.example/1"] - started["https://b.example/1"]) < 1


def test_a_redirect_on_the_same_site_is_followed_without_waiting(monkeypatch):
    started = _start_times(monkeypatch, ["https://a.example/moved"], 5, site)

    assert started["https://a.example/ok"] - started["https://a.example/moved"] < 1


def test_a_redirect_to_a_site_just_visited_waits_its_turn(monkeypatch):
    def handler(request):
        if request.url.host == "b.example":
            return httpx.Response(302, headers={"location": "https://a.example/2"})
        return httpx.Response(200)

    started = _start_times(
        monkeypatch, ["https://a.example/1", "https://b.example/1"], 0.2, handler
    )

    assert (
        abs(started["https://a.example/2"] - started["https://a.example/1"]) >= 0.2 - CLOCK_MARGIN
    )


def test_a_not_found_is_not_retried():
    _, requested, _ = check(["https://a.example/gone"])

    assert len(requested) == 1


def certificate_error(verify_code: int):
    def handler(request):
        cause = ssl.SSLCertVerificationError(1, "certificate verify failed")
        cause.verify_code = verify_code
        raise httpx.ConnectError("certificate verify failed", request=request) from cause

    return handler


def test_a_missing_intermediate_certificate_is_checked_without_verification():
    answers = iter([certificate_error(20), lambda request: httpx.Response(404)])

    broken, requested, _ = check(["https://a.example/x"], lambda request: next(answers)(request))

    assert broken == {"https://a.example/x": 404}
    assert len(requested) == 2


@pytest.mark.parametrize("verify_code", [10, 18, 62])
def test_an_expired_self_signed_or_mismatched_certificate_is_broken(verify_code):
    broken, requested, _ = check(["https://a.example/x"], certificate_error(verify_code))

    assert broken == {"https://a.example/x": None}
    assert len(requested) == 1


def test_only_one_client_skips_certificate_verification():
    clients = []
    real_client = httpx.AsyncClient

    def spy(**kwargs):
        clients.append(kwargs.get("verify", True))
        return real_client(**kwargs)

    with patch.object(checker.httpx, "AsyncClient", side_effect=spy):
        check(["https://a.example/ok"])

    assert sorted(clients) == [False, True]


def test_redirects_are_followed():
    broken, requested, _ = check(["https://a.example/moved", "https://a.example/loop"])

    assert broken == {"https://a.example/loop": None}
    assert "https://a.example/ok" in requested


def test_a_redirect_to_an_internal_address_is_not_followed():
    broken, requested, _ = check(["https://a.example/to-internal"])

    assert broken == {"https://a.example/to-internal": None}
    assert not any("intern.example" in url for url in requested)


def test_internal_addresses_are_never_requested():
    broken, requested, _ = check(["http://metadata.example/latest", "http://10.0.0.1/"])

    assert broken == {"http://metadata.example/latest": None, "http://10.0.0.1/": None}
    assert requested == []


def test_each_url_is_requested_once():
    _, requested, _ = check(["https://a.example/ok"] * 3)

    assert requested == ["https://a.example/ok"]


def test_requests_look_like_a_browser():
    _, _, requests = check(["https://a.example/ok"])

    assert "Chrome" in requests[0].headers["user-agent"]


def test_links_still_running_after_the_budget_are_left_out():
    async def slow(request):
        await asyncio.sleep(5)
        return httpx.Response(404)

    broken = checker.check_links(
        ["https://a.example/slow"], budget=0.05, transport=httpx.MockTransport(slow)
    )

    assert broken == {}


def test_every_request_has_a_finite_timeout():
    assert checker.TIMEOUT.connect and checker.TIMEOUT.read


def test_no_links_means_no_client():
    with patch.object(checker.httpx, "AsyncClient") as client:
        assert checker.check_links([]) == {}

    client.assert_not_called()
