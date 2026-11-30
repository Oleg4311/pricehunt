"""Source parsers on synthetic pages."""
import asyncio
import json

import httpx
import pytest

from app.parsers import marketplaces, runet
from app.parsers.common import ProductItem
from app.parsers.http_client import Fetcher
from app.parsers.marketplaces import OzonParser, WildberriesParser, YandexMarketParser, node_price
from app.parsers.runet import RunetParser


def serve(monkeypatch, module, handler):
    monkeypatch.setattr(module, "Fetcher", lambda: Fetcher(transport=httpx.MockTransport(handler)))


def page_with(state):
    return f"<html><script>window.__INITIAL_STATE__ = {json.dumps(state, ensure_ascii=False)};</script></html>"


@pytest.mark.parametrize(
    ("node", "price"),
    [
        ({"price": {"discount": {"percent": 15}, "value": 1990}}, 1990),
        ({"prices": {"min": {"value": "2500"}}}, 2500),
        ({"price": "3 100 ₽"}, 3100),
        ({"id": 1}, 0),
    ],
)
def test_node_price(node, price):
    assert node_price(node) == price


@pytest.mark.parametrize("parser_class", [WildberriesParser, OzonParser, YandexMarketParser])
def test_marketplace_reads_its_public_search_page(monkeypatch, parser_class):
    requested = []
    host = parser_class.host

    def handler(request):
        requested.append(str(request.url))
        if request.url.path == "/robots.txt":
            return httpx.Response(404)
        products = [
            {"name": "Ноутбук Пример", "url": "/product/1", "price": 45990},
            {"name": "Реклама", "url": "https://ads.example.com/x", "price": 1},
        ]
        return httpx.Response(200, text=page_with({"items": products}))

    serve(monkeypatch, marketplaces, handler)
    result = asyncio.run(parser_class().search("ноутбук"))
    assert result.status == "ok"
    assert [(i.title, i.price, i.url) for i in result.items] == [("Ноутбук Пример", 45990, f"https://{host}/product/1")]
    # robots.txt and the search page: nothing else is requested
    assert len(requested) == 2


@pytest.mark.parametrize(("code", "status"), [(403, "blocked"), (429, "blocked"), (498, "blocked"), (500, "error")])
def test_marketplace_reports_a_refusal_after_one_attempt(monkeypatch, code, status):
    paths = []

    def handler(request):
        paths.append(request.url.path)
        return httpx.Response(404 if request.url.path == "/robots.txt" else code)

    serve(monkeypatch, marketplaces, handler)
    result = asyncio.run(OzonParser().search("ноутбук"))
    assert (result.status, result.items) == (status, [])
    assert paths == ["/robots.txt", "/search/"]


def test_shops_that_refuse_are_reported_as_blocked(monkeypatch):
    seen = []

    def handler(request):
        seen.append(request.url.host)
        return httpx.Response(403)

    serve(monkeypatch, runet, handler)
    result = asyncio.run(RunetParser().search("принтер", category="office"))
    assert result.status == "blocked"
    assert sorted(result.diagnostics["refused"]) == sorted(runet.SITE_POOL["office"])
    assert len(seen) == len(set(seen))  # one request per shop, no retries or other pages


def test_shop_product_page_is_parsed(monkeypatch):
    monkeypatch.setitem(runet.SITE_POOL, "office", ["oldi.ru"])
    product = {"@type": "Product", "name": "Принтер Пример", "offers": {"price": "9900.00"}}

    def handler(request):
        path = request.url.path
        if path == "/robots.txt":
            return httpx.Response(404)
        if path.startswith("/search"):
            return httpx.Response(200, text='<a href="/catalog/element/1">Принтер</a>')
        return httpx.Response(200, text=f'<script type="application/ld+json">{json.dumps(product)}</script>')

    serve(monkeypatch, runet, handler)
    result = asyncio.run(RunetParser().search("принтер", category="office"))
    assert [(i.title, i.price, i.seller) for i in result.items] == [("Принтер Пример", 9900, "OLDI")]


def test_runet_availability_checks_the_negative_first():
    parser = RunetParser()
    missing, present = ProductItem(), ProductItem()
    parser._enrich_geo_availability(missing, "<p>Нет в наличии</p>", "Москва")
    parser._enrich_geo_availability(present, "<p>Есть в наличии</p>", "Москва")
    assert missing.availability == "limited_or_out_of_stock"
    assert present.availability == "in_stock"


def test_runet_keeps_only_product_links_of_the_host():
    links = ["https://oldi.ru/catalog/element/1", "https://other.example.com/catalog/2", "https://oldi.ru/about"]
    assert RunetParser()._filter_links(links, "oldi.ru", {"allow": ["/catalog/"]}) == links[:1]
