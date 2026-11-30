"""Orchestration with fake sources."""
import asyncio

import pytest

from app.parsers import service
from app.parsers.common import ProductItem, SourceResult


def offer(source, title="Ноутбук Пример", price=100.0, n=1):
    return ProductItem(source=source, title=title, price=price, url=f"https://example.com/{source}/{n}")


@pytest.fixture
def fake_sources(monkeypatch):
    """WB answers, Ozon is blocked, Yandex raises, runet is empty."""
    monkeypatch.setenv("DEMO_MODE", "0")  # the live pipeline, on fake parsers
    calls = []

    def parser(source, behaviour):
        class Fake:
            async def search(self, query, region="", limit=10, category=""):
                calls.append(source)
                return behaviour(source)

        return Fake

    def boom(source):
        raise RuntimeError("synthetic failure")

    offers = [offer("wildberries", price=100.0 * n, n=n) for n in (3, 2, 4)]
    monkeypatch.setattr(service, "PARSERS", {
        "wildberries": parser("wildberries", lambda s: SourceResult(s, "ok", items=list(offers))),
        "ozon": parser("ozon", lambda s: SourceResult(s, "blocked", errorReason="synthetic block")),
        "yandex_market": parser("yandex_market", boom),
        "runet": parser("runet", lambda s: SourceResult(s, "empty")),
    })
    return calls


def run(query="ноутбук", limit=10):
    return asyncio.run(service.search_products(query, "office", "Москва", limit))


def test_one_failing_source_does_not_break_the_others(fake_sources):
    result = run()
    assert result["groups"]["wildberries"]["status"] == "ok"
    assert result["groups"]["yandex_market"]["status"] == "error"
    assert result["groups"]["runet"]["status"] == "empty"
    assert result["summary"]["sourcesUsed"] == ["wildberries"]
    assert (result["summary"]["minPrice"], result["summary"]["maxPrice"]) == (200, 400)
    assert result["demoMode"] is False


def test_blocked_stays_blocked_and_is_not_retried(fake_sources):
    ozon = run()["groups"]["ozon"]
    assert (ozon["status"], ozon["count"], ozon["errorReason"]) == ("blocked", 0, "synthetic block")
    assert sorted(fake_sources) == ["ozon", "runet", "wildberries", "yandex_market"]


def test_limit_applies_per_source(fake_sources):
    assert run(limit=2)["groups"]["wildberries"]["count"] == 2


def test_irrelevant_and_linkless_items_are_dropped():
    items = [offer("runet"), offer("runet", title="Садовый шланг", n=2), ProductItem(title="Ноутбук без ссылки")]
    result = service._postprocess(SourceResult("runet", "ok", items=items), "ноутбук", 10)
    assert [i.title for i in result.items] == ["Ноутбук Пример"]
