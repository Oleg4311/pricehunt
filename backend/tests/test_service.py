"""Orchestration with fake sources."""
import asyncio

import pytest

from app.parsers import service
from app.parsers.aggregator import AggregatorParser
from app.parsers.common import ProductItem, SourceResult


def offer(source, title="Ноутбук Пример", price=100.0, n=1):
    return ProductItem(source=source, title=title, price=price, url=f"https://example.com/{source}/{n}")


@pytest.fixture
def fake_sources(monkeypatch):
    """Direct parsers: WB answers, Ozon is blocked, Yandex raises, runet is empty."""
    calls = {"price_ru": 0}

    def parser(source, behaviour):
        class Fake:
            async def search(self, query, region="", limit=10, category=""):
                return behaviour(source)

        return Fake

    def boom(source):
        raise RuntimeError("synthetic failure")

    monkeypatch.setattr(service, "PARSERS", {
        "wildberries": parser("wildberries", lambda s: SourceResult(s, "ok", items=[offer(s, price=300)])),
        "ozon": parser("ozon", lambda s: SourceResult(s, "blocked", errorReason="synthetic block")),
        "yandex_market": parser("yandex_market", boom),
        "runet": parser("runet", lambda s: SourceResult(s, "empty")),
    })

    async def price_ru(self, query, region="", limit=10, category=""):
        calls["price_ru"] += 1
        items = [offer("ozon", price=200, n=n) for n in range(5)]
        return SourceResult("aggregator", "ok", items=items)

    monkeypatch.setattr(AggregatorParser, "search", price_ru)
    return calls


def run(query="ноутбук", limit=10):
    return asyncio.run(service.search_products(query, "office", "Москва", limit))


def test_price_ru_is_queried_once_per_search(fake_sources):
    run()
    assert fake_sources["price_ru"] == 1


def test_one_failing_source_does_not_break_the_others(fake_sources):
    result = run()
    assert result["groups"]["wildberries"]["status"] == "ok"
    assert result["groups"]["yandex_market"]["status"] == "error"
    assert result["groups"]["runet"]["status"] == "empty"
    assert result["summary"]["sourcesUsed"] == ["wildberries", "ozon"]
    assert (result["summary"]["minPrice"], result["summary"]["maxPrice"]) == (200, 300)
    assert result["demoMode"] is False


def test_price_ru_offers_keep_the_direct_status_visible(fake_sources):
    ozon = run()["groups"]["ozon"]
    assert (ozon["status"], ozon["count"]) == ("ok", 5)
    assert ozon["diagnostics"]["directStatus"] == "blocked"
    assert ozon["diagnostics"]["directErrorReason"] == "synthetic block"
    assert ozon["diagnostics"]["priceRuAugmentation"]["itemsAdded"] == 5


def test_limit_applies_per_source(fake_sources):
    assert run(limit=2)["groups"]["ozon"]["count"] == 2


def test_irrelevant_and_linkless_items_are_dropped():
    items = [offer("runet"), offer("runet", title="Садовый шланг", n=2), ProductItem(title="Ноутбук без ссылки")]
    result = service._postprocess(SourceResult("runet", "ok", items=items), "ноутбук", 10)
    assert [i.title for i in result.items] == ["Ноутбук Пример"]


def test_last_successful_answer_is_reused_after_a_failure(monkeypatch):
    answers = [SourceResult("ozon", "ok", items=[offer("ozon")]), SourceResult("ozon", "blocked")]

    class Fake:
        async def search(self, *args, **kwargs):
            return answers.pop(0)

    monkeypatch.setitem(service.PARSERS, "ozon", Fake)

    async def twice():
        for _ in range(2):
            result = await service._run_source("ozon", "q", ["q"], "office", "Москва", 5)
        return result

    result = asyncio.run(twice())
    assert result.status == "ok" and result.diagnostics == {"cacheHit": True}
