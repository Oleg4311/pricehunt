"""Extraction from synthetic HTML and JSON."""
import json

import pytest

from app.parsers.common import ProductItem, calculate_relevance, normalize_price
from app.parsers.extractors import (
    extract_dom_cards,
    extract_initial_state,
    extract_product_from_html,
    extract_ym_apiary_products,
    find_products_in_json,
)

URL = "https://shop.example.com/product/1"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("1299.00", 1299),
        ("1 299,50 ₽", 1299.5),
        ("45\xa0990 руб.", 45990),
        ("12,990", 12990),
        ("1.299", 1299),
        (4990, 4990),
        ("нет цены", 0),
        (None, 0),
        (0, 0),
    ],
)
def test_normalize_price(raw, expected):
    assert normalize_price(raw) == expected


def test_jsonld_product():
    data = {
        "@type": "Product",
        "name": "Принтер Пример",
        "brand": {"name": "Пример"},
        "offers": [{"@type": "Offer", "price": "11990.00", "availability": "InStock"}],
        "aggregateRating": {"ratingValue": "4,7", "reviewCount": "1 200"},
    }
    html = f'<script type="application/ld+json">{json.dumps(data, ensure_ascii=False)}</script>'
    item = extract_product_from_html(html, URL, "runet")
    assert (item.title, item.brand, item.price) == ("Принтер Пример", "Пример", 11990)
    assert (item.rating, item.reviewsCount, item.availability) == (4.7, 1200, "InStock")


def test_aggregate_offer_low_price():
    data = {"@type": "Product", "name": "Шины Пример", "offers": {"@type": "AggregateOffer", "lowPrice": 5100}}
    html = f'<script type="application/ld+json">{json.dumps(data)}</script>'
    assert extract_product_from_html(html, URL, "runet").price == 5100


def test_price_and_rating_are_not_invented():
    html = (
        '<html><head><meta name="viewport" content="width=device-width, initial-scale=1.0"></head>'
        "<body><h1>Товар</h1><p>Артикул 55123, диагональ 15.6, версия 3.2</p></body></html>"
    )
    item = extract_product_from_html(html, URL, "runet")
    assert (item.price, item.rating) == (0, 0)


def test_price_and_rating_from_text():
    html = "<html><body><h1>Товар</h1><p>Цена 12 490 ₽. Рейтинг: 4,8</p></body></html>"
    item = extract_product_from_html(html, URL, "runet")
    assert (item.price, item.rating) == (12490, 4.8)


def test_dom_cards_need_a_currency_for_a_text_price():
    html = (
        '<article><h3>Монитор 27 дюймов</h3><a href="/a/1">открыть</a></article>'
        '<article><h3>Монитор 24 дюйма</h3><a href="/a/2">открыть</a><span>9 990 ₽</span></article>'
    )
    cards = extract_dom_cards(html, "https://shop.example.com/")
    assert [card["price"] for card in cards] == [0, 9990]
    assert cards[0]["url"] == "https://shop.example.com/a/1"


def test_initial_state_and_product_search():
    state = {"search": {"items": [{"name": "A", "price": 100, "id": 1}, {"unrelated": True}]}}
    html = f"<script>window.__INITIAL_STATE__ = {json.dumps(state)};</script>"
    [data] = extract_initial_state(html)
    assert [p["name"] for p in find_products_in_json(data)] == ["A"]


def test_yandex_apiary_patch():
    patch = {"widgets": {"w": {"1": {"title": "Ноутбук", "productId": 7, "price": {"value": "50000"}}}}}
    html = f'<noframes data-apiary="patch">{json.dumps(patch)}</noframes><noframes data-apiary="patch">{{broken</noframes>'
    [product] = extract_ym_apiary_products(html)
    assert product["url"] == "https://market.yandex.ru/product/7"
    assert product["price"] == "50000"


def test_relevance_prefers_matching_title():
    good = ProductItem(title="Шины зимние 205/55 R16")
    bad = ProductItem(title="Чехол для телефона")
    query = "шины 205/55 R16"
    assert calculate_relevance(query, good) > 0.8
    assert calculate_relevance(query, bad) < 0.2
