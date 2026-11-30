"""A polite HTTP client: honest User-Agent, robots.txt, moderate request rate.

A refusal (HTTP status, robots.txt rule or a captcha page) is final. It is reported as
``blocked`` and the host is left alone for a while; nothing tries to get around it.
"""
from __future__ import annotations

import asyncio
import logging
import time
from dataclasses import dataclass
from urllib.parse import urljoin, urlparse

import httpx

from app.parsers.common import detect_blocked_page
from app.parsers.robots import RobotsRules

logger = logging.getLogger(__name__)

ROBOTS_AGENT = "PriceHunt"
USER_AGENT = f"{ROBOTS_AGENT}/2.0 (educational price search prototype)"
HEADERS = {"User-Agent": USER_AGENT, "Accept-Language": "ru-RU,ru;q=0.9"}

REFUSAL_CODES = frozenset({401, 403, 407, 418, 429, 451, 498, 503})
MIN_DELAY_SEC = 2.0
REFUSAL_PAUSE_SEC = 600.0
ROBOTS_TTL_SEC = 3600.0
MAX_REDIRECTS = 5


@dataclass
class FetchResponse:
    url: str
    status_code: int = 0
    text: str = ""
    blocked: bool = False
    error: str = ""
    reason: str = ""


class HostPolicy:
    """What is remembered about each host between requests."""

    def __init__(self, min_delay: float = MIN_DELAY_SEC) -> None:
        self.min_delay = min_delay
        self._next_slot: dict[str, float] = {}
        self._refused: dict[str, tuple[float, str]] = {}
        self._robots: dict[str, tuple[float, RobotsRules]] = {}

    def refusal(self, host: str) -> str:
        until, reason = self._refused.get(host, (0.0, ""))
        return reason if until > time.monotonic() else ""

    def refuse(self, host: str, reason: str) -> None:
        self._refused[host] = (time.monotonic() + REFUSAL_PAUSE_SEC, reason)
        logger.info("[http] %s refused access: %s", host, reason)

    async def wait_turn(self, host: str) -> None:
        """Requests to one host start at least ``min_delay`` (or Crawl-delay) apart."""
        delay = self.min_delay
        cached = self._robots.get(host)
        if cached:
            delay = max(delay, cached[1].crawl_delay)
        now = time.monotonic()
        slot = max(now, self._next_slot.get(host, 0.0))
        self._next_slot[host] = slot + delay
        if slot > now:
            await asyncio.sleep(slot - now)

    def cached_robots(self, host: str) -> RobotsRules | None:
        expires, rules = self._robots.get(host, (0.0, None))
        return rules if expires > time.monotonic() else None

    def store_robots(self, host: str, text: str) -> RobotsRules:
        rules = RobotsRules(text, ROBOTS_AGENT)
        self._robots[host] = (time.monotonic() + ROBOTS_TTL_SEC, rules)
        return rules


host_policy = HostPolicy()


class Fetcher:
    def __init__(self, policy: HostPolicy | None = None, transport: httpx.AsyncBaseTransport | None = None) -> None:
        self._policy = policy or host_policy
        self._client = httpx.AsyncClient(
            headers=HEADERS,
            timeout=httpx.Timeout(10.0, connect=5.0),
            follow_redirects=False,  # every hop is checked against robots.txt
            transport=transport,
        )

    async def get_text(self, url: str) -> FetchResponse:
        try:
            for _ in range(MAX_REDIRECTS + 1):
                host = urlparse(url).netloc
                refused = self._policy.refusal(host)
                if refused:
                    return FetchResponse(url, blocked=True, reason=refused)
                if urlparse(url).path != "/robots.txt":
                    denied = await self._check_robots(url)
                    if denied:
                        return denied
                response = await self._send(url)
                if response.status_code in REFUSAL_CODES:
                    reason = f"{host} answered HTTP {response.status_code}"
                    self._policy.refuse(host, reason)
                    return FetchResponse(url, response.status_code, blocked=True, reason=reason)
                if response.is_redirect and response.headers.get("location"):
                    url = urljoin(url, response.headers["location"])
                    continue
                if response.status_code >= 400:
                    reason = f"{host} answered HTTP {response.status_code}"
                    return FetchResponse(url, response.status_code, error=reason, reason=reason)
                # robots.txt may legitimately mention captcha pages.
                is_robots = urlparse(url).path == "/robots.txt"
                if not is_robots and detect_blocked_page(response.text[:80_000], response.status_code):
                    reason = f"{host} showed an access restriction or captcha page"
                    self._policy.refuse(host, reason)
                    return FetchResponse(url, response.status_code, blocked=True, reason=reason)
                return FetchResponse(url, response.status_code, text=response.text)
            return FetchResponse(url, error="too many redirects", reason="too many redirects")
        except httpx.HTTPError as exc:
            reason = f"request failed: {type(exc).__name__}"
            return FetchResponse(url, error=reason, reason=reason)

    async def _send(self, url: str) -> httpx.Response:
        await self._policy.wait_turn(urlparse(url).netloc)
        return await self._client.get(url)

    async def _check_robots(self, url: str) -> FetchResponse | None:
        """None if robots.txt allows the page, otherwise the response to return instead."""
        parsed = urlparse(url)
        host = parsed.netloc
        rules = self._policy.cached_robots(host)
        if rules is None:
            robots = await self.get_text(f"{parsed.scheme}://{host}/robots.txt")
            if robots.blocked:
                return FetchResponse(url, robots.status_code, blocked=True, reason=robots.reason)
            if robots.error and not 400 <= robots.status_code < 500:
                reason = f"robots.txt of {host} is unavailable"
                return FetchResponse(url, error=reason, reason=reason)
            # A missing robots.txt (404 and similar) means there are no rules.
            rules = self._policy.store_robots(host, robots.text)
        if not rules.allows(url):
            return FetchResponse(url, blocked=True, reason=f"robots.txt of {host} disallows this page")
        return None

    async def close(self) -> None:
        await self._client.aclose()

    async def __aenter__(self) -> Fetcher:
        return self

    async def __aexit__(self, *_: object) -> None:
        await self.close()
