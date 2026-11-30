"""Source parsers on synthetic payloads shaped like the structures the code reads."""
import asyncio
import logging

from app.parsers.aggregator import AggregatorParser
from app.parsers.common import ProductItem
from app.parsers.http_client import ProxyManager, mask_proxy
from app.parsers.ozon import OzonParser
from app.parsers.runet import RunetParser
from app.parsers.wildberries import WildberriesParser
from app.parsers.yandex_market import YandexMarketParser


def test_wildberries_prices_are_converted_from_kopecks():
    raw = {
        "id": 12345678,
        "name": "Куртка",
        "brand": "Пример",
        "sizes": [{"name": "48", "price": {"total": 749000, "basic": 999000}}],
        "reviewRating": 4.5,
        "feedbacks": 10,
    }
    item = WildberriesParser()._from_search_product(raw, "Москва", "clothes")
    assert (item.price, item.oldPrice) == (7490, 9990)
    assert item.title == "Пример Куртка"
    assert item.url == "https://www.wildberries.ru/catalog/12345678/detail.aspx"


def test_ozon_items_from_stringified_widget_state():
    data = {"widgetStates": {"x": '{"items": [{"title": "Ноутбук", "link": "/product/demo-1/", "price": "45 990 ₽"}]}'}}
    [item] = OzonParser()._items_from_json(data, "Москва", "office", 5)
    assert (item.title, item.price) == ("Ноутбук", 45990)
    assert item.url == "https://www.ozon.ru/product/demo-1/"


def test_yandex_nested_price():
    parser = YandexMarketParser()
    assert parser._extract_price({"price": {"discount": {"percent": 15}, "value": 1990}}) == 1990
    assert parser._extract_price({"prices": {"min": {"value": "2500"}}}) == 2500
    assert parser._extract_price({"price": "3 100"}) == 3100


def test_price_ru_offer_is_attributed_to_its_shop():
    parser = AggregatorParser()
    raw = {"name": "Принтер", "price": 10000, "slug": "p/demo", "shop_info": {"name": "Ozon", "site": "https://ozon.ru"}}
    item = parser._item_from_price_ru(raw, "Москва", "office")
    assert (item.source, item.price, item.url) == ("ozon", 10000, "https://price.ru/p/demo/")

    other = raw | {"shop_info": {"name": "Демо-магазин", "site": "https://www.shop.example.com"}}
    item = parser._item_from_price_ru(other, "Москва", "office")
    assert (item.source, item.realSourceHost) == ("runet", "shop.example.com")


def test_price_ru_raw_dump_is_off_by_default(monkeypatch, tmp_path):
    monkeypatch.delenv("PRICE_RU_DUMP_RAW_OFFERS", raising=False)
    monkeypatch.setenv("PRICE_RU_DUMP_DIR", str(tmp_path))
    AggregatorParser()._dump_raw_offers(query="q", page=1, payload=[], debug={})
    assert list(tmp_path.iterdir()) == []


def test_price_ru_search_maps_a_synthetic_response(monkeypatch):
    async def fake_post(self, url, payload, timeout=15):
        offer = {"name": "Принтер", "price": 9000, "slug": "demo", "shop_info": {"name": "Wildberries"}}
        return {"items": [offer, offer]}

    monkeypatch.setattr(AggregatorParser, "_post_price_ru_json", fake_post)
    result = asyncio.run(AggregatorParser().search("принтер", category="office"))
    assert result.status == "ok"
    assert [(i.source, i.price) for i in result.items] == [("wildberries", 9000)]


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


def test_proxy_credentials_never_reach_the_log(monkeypatch, caplog):
    monkeypatch.setenv("PROXY_URL", "http://demo-user:demo-secret@proxy.example.com:8080")
    monkeypatch.delenv("PROXY_LIST", raising=False)
    manager = ProxyManager()
    with caplog.at_level(logging.INFO):
        manager.report_failure(manager.get(), 403)
    assert "proxy.example.com:8080" in caplog.text
    assert "demo-secret" not in caplog.text and "demo-user" not in caplog.text
    assert mask_proxy("demo-user:demo-secret@proxy.example.com") == "***"
