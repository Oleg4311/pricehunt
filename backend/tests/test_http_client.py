"""The client identifies itself, obeys robots.txt, keeps its pace and accepts refusals."""
import asyncio
import time

import httpx

from app.parsers.http_client import USER_AGENT, Fetcher, HostPolicy

PAGE = "https://shop.example.com/search?q=a"


def fetch(handler, *urls, policy=None):
    requests = []

    def record(request):
        requests.append(request)
        return handler(request)

    async def run():
        async with Fetcher(policy or HostPolicy(min_delay=0), httpx.MockTransport(record)) as fetcher:
            return [await fetcher.get_text(url) for url in urls or (PAGE,)]

    return asyncio.run(run()), requests


def site(robots="", page=None):
    def handler(request):
        if request.url.path == "/robots.txt":
            return httpx.Response(200, text=robots)
        return page(request) if page else httpx.Response(200, text="<h1>ok</h1>")

    return handler


def test_user_agent_is_honest_and_nothing_pretends_to_be_a_browser():
    [response], requests = fetch(site())
    assert response.text == "<h1>ok</h1>"
    for request in requests:
        assert request.headers["user-agent"] == USER_AGENT and USER_AGENT.startswith("PriceHunt/")
        assert "mozilla" not in USER_AGENT.lower()
        assert "referer" not in request.headers and "origin" not in request.headers


def test_robots_txt_disallow_is_respected():
    [response], requests = fetch(site("User-agent: *\nDisallow: /search"))
    assert response.blocked and "robots.txt" in response.reason
    assert [r.url.path for r in requests] == ["/robots.txt"]


def test_unavailable_robots_txt_means_no_request():
    [response], requests = fetch(lambda request: httpx.Response(500))
    assert response.error and not response.blocked and len(requests) == 1


def test_refusal_stops_further_requests_to_the_host():
    handler = site(page=lambda request: httpx.Response(429))
    responses, requests = fetch(handler, PAGE, "https://shop.example.com/product/1")
    assert [r.blocked for r in responses] == [True, True]
    assert [r.url.path for r in requests] == ["/robots.txt", "/search"]


def test_captcha_page_is_a_refusal():
    page = lambda request: httpx.Response(200, text="<h1>Подтвердите, что вы не робот</h1>")  # noqa: E731
    [response], _ = fetch(site(page=page))
    assert response.blocked and response.text == ""


def test_captcha_script_alone_is_not_a_refusal():
    page = lambda request: httpx.Response(200, text='<script src="/captcha.js">captcha()</script><h1>Товар</h1>')  # noqa: E731
    [response], _ = fetch(site(page=page))
    assert not response.blocked and "Товар" in response.text


def test_robots_txt_that_mentions_captcha_is_not_a_refusal():
    [response], _ = fetch(site("User-agent: *\nDisallow: /showcaptcha"))
    assert not response.blocked


def test_redirect_target_is_checked_against_robots_txt():
    page = lambda request: httpx.Response(302, headers={"location": "/private"})  # noqa: E731
    [response], requests = fetch(site("User-agent: *\nDisallow: /private", page))
    assert response.blocked
    assert [r.url.path for r in requests] == ["/robots.txt", "/search"]


def test_requests_to_one_host_are_spaced():
    started = time.monotonic()
    fetch(site(), PAGE, PAGE, policy=HostPolicy(min_delay=0.1))
    assert time.monotonic() - started >= 0.18  # robots.txt and two pages: two pauses
