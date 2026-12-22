import asyncio
import ssl
from collections import defaultdict
from collections.abc import Iterable
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from urllib.parse import urljoin, urlsplit

import httpx

from .guard import is_allowed, own_host

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/109.0.0.0 Safari/537.36"
)
HEADERS = {"User-Agent": USER_AGENT}
TIMEOUT = httpx.Timeout(10, connect=5)
MAX_REDIRECTS = 5
MAX_PARALLEL = 10
MAX_PARALLEL_PER_HOST = 2
MIN_HOST_INTERVAL = 0.5
RETRY_DELAY = 2.0
MAX_RETRY_AFTER = 30.0
MISSING_INTERMEDIATE = {
    20,  # X509_V_ERR_UNABLE_TO_GET_ISSUER_CERT_LOCALLY
    21,  # X509_V_ERR_UNABLE_TO_VERIFY_LEAF_SIGNATURE
}

BrokenLinks = dict[str, int | None]


def check_links(
    urls: Iterable[str],
    *,
    budget: float | None = None,
    transport: httpx.AsyncBaseTransport | None = None,
) -> BrokenLinks:
    """The broken links among ``urls``: url → status code, or ``None`` when no
    status came back. A link still unchecked after ``budget`` seconds is left
    out rather than reported."""
    unique = list(dict.fromkeys(urls))
    if not unique:
        return {}
    return asyncio.run(_check_all(unique, budget, transport))


async def _check_all(
    urls: list[str], budget: float | None, transport: httpx.AsyncBaseTransport | None
) -> BrokenLinks:
    overall = asyncio.Semaphore(MAX_PARALLEL)
    per_host: defaultdict[str, asyncio.Semaphore] = defaultdict(
        lambda: asyncio.Semaphore(MAX_PARALLEL_PER_HOST)
    )

    async with (
        httpx.AsyncClient(headers=HEADERS, timeout=TIMEOUT, transport=transport) as client,
        httpx.AsyncClient(
            headers=HEADERS,
            timeout=TIMEOUT,
            transport=transport,
            # S501: only for a missing intermediate certificate, status only
            verify=False,  # noqa: S501
        ) as unverified,
    ):
        run = _Run(client, unverified, own_host())

        async def check(url: str) -> tuple[str, int | None]:
            async with per_host[_host(url)], overall:
                return url, await run.check(url)

        tasks = [asyncio.create_task(check(url)) for url in urls]
        done, pending = await asyncio.wait(tasks, timeout=budget)
        for task in pending:
            task.cancel()
        await asyncio.gather(*pending, return_exceptions=True)

    return {
        url: status
        for url, status in (task.result() for task in done)
        if status is None or status >= 400
    }


def _host(url: str) -> str:
    try:
        return urlsplit(url).hostname or url
    except ValueError:
        return url


def retry_delay(retry_after: str | None) -> float | None:
    """Seconds to wait before the retry, or ``None`` when the site asks for
    longer than ``MAX_RETRY_AFTER``."""
    if retry_after is None:
        return RETRY_DELAY
    try:
        seconds = float(retry_after)
    except ValueError:
        try:
            seconds = (parsedate_to_datetime(retry_after) - datetime.now(UTC)).total_seconds()
        except (TypeError, ValueError):
            return RETRY_DELAY
    if seconds > MAX_RETRY_AFTER:
        return None
    return max(seconds, 0.0)


async def _get(client: httpx.AsyncClient, url: str) -> tuple[int, str | None, str | None]:
    """Status, redirect target and Retry-After of one request."""
    async with client.stream("GET", url) as response:
        location = response.headers.get("location")
        if response.is_redirect and location:
            return response.status_code, location, None
        return response.status_code, None, response.headers.get("retry-after")


def _missing_intermediate(error: BaseException | None) -> bool:
    """The site leaves out an intermediate certificate. Browsers fetch it
    themselves, so for a visitor the page opens."""
    while error is not None:
        if isinstance(error, ssl.SSLCertVerificationError):
            return error.verify_code in MISSING_INTERMEDIATE
        error = error.__cause__ or error.__context__
    return False


class _Run:
    def __init__(self, client: httpx.AsyncClient, unverified: httpx.AsyncClient, allowed_host: str):
        self.client = client
        self.unverified = unverified
        self.allowed_host = allowed_host
        self.next_start: dict[str, float] = {}
        self.host_locks: defaultdict[str, asyncio.Lock] = defaultdict(asyncio.Lock)

    async def check(self, url: str) -> int | None:
        status, delay = await self._attempt(url)
        if delay is not None:
            await asyncio.sleep(delay)
            status, _ = await self._attempt(url)
        return status

    async def _attempt(self, url: str) -> tuple[int | None, float | None]:
        try:
            status, retry_after = await self._status(url)
        except httpx.TimeoutException:
            return None, RETRY_DELAY
        except (httpx.HTTPError, httpx.InvalidURL, ValueError):
            return None, None
        if status is not None and (status == 429 or status >= 500):
            return status, retry_delay(retry_after)
        return status, None

    async def _status(self, url: str) -> tuple[int | None, str | None]:
        previous_host = None
        for _ in range(MAX_REDIRECTS + 1):
            if not await is_allowed(url, self.allowed_host):
                return None, None
            host = _host(url)
            if host != previous_host:
                await self._pace(host)
            previous_host = host
            try:
                status, location, retry_after = await _get(self.client, url)
            except httpx.ConnectError as error:
                if not _missing_intermediate(error):
                    raise
                status, location, retry_after = await _get(self.unverified, url)
            if location is None:
                return status, retry_after
            url = urljoin(url, location)
        return None, None

    async def _pace(self, host: str) -> None:
        """At least ``MIN_HOST_INTERVAL`` seconds between two links checked on one
        host. A redirect that stays on the host follows without waiting."""
        loop = asyncio.get_running_loop()
        async with self.host_locks[host]:
            now = loop.time()
            start = max(now, self.next_start.get(host, now))
            self.next_start[host] = start + MIN_HOST_INTERVAL
        await asyncio.sleep(start - now)
