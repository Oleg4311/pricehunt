"""Marketplaces: one request for the public search page, then parsing of what it contains.

No browser, no internal APIs. If the site refuses the request, the source is ``blocked``.
"""
from __future__ import annotations

from typing import Any
from urllib.parse import quote_plus, urlparse

from app.parsers.common import ProductItem, SourceResult, clean_text, default_geo, normalize_price, normalize_url
from app.parsers.extractors import (
    extract_characteristics_from_json,
    extract_dom_cards,
    extract_embedded_json,
    extract_ym_apiary_products,
    find_products_in_json,
)
from app.parsers.http_client import Fetcher


def _first_text(node: dict, keys: tuple[str, ...]) -> str:
    return next((node[key] for key in keys if isinstance(node.get(key), str) and node[key]), "")


def node_price(node: dict) -> float:
    """Price from a product node: a scalar field or {"value": ...} / {"min": {"value": ...}}."""
    for key in ("price", "finalPrice", "currentPrice", "priceValue", "prices"):
        value = node.get(key)
        if isinstance(value, dict):
            value = value.get("value") or value.get("min") or value.get("current")
            if isinstance(value, dict):
                value = value.get("value") or value.get("amount")
        if isinstance(value, (int, float, str)):
            price = normalize_price(value)
            if price:
                return price
    return 0


class MarketplaceParser:
    source = ""
    host = ""
    search_template = ""

    def search_url(self, query: str, region: str) -> str:
        return self.search_template.format(q=quote_plus(query))

    async def search(self, query: str, region: str = "Москва", limit: int = 10, category: str = "") -> SourceResult:
        url = self.search_url(query, region)
        async with Fetcher() as fetcher:
            response = await fetcher.get_text(url)
        diagnostics = {"url": url, "httpStatus": response.status_code}
        if response.blocked or response.error:
            status = "blocked" if response.blocked else "error"
            return SourceResult(self.source, status, errorReason=response.reason, diagnostics=diagnostics)
        items = self.parse(response.text, region, category, limit)
        return SourceResult(self.source, "ok" if items else "empty", len(items), "", items, diagnostics=diagnostics)

    def parse(self, html: str, region: str, category: str, limit: int) -> list[ProductItem]:
        nodes = self.page_nodes(html)
        items = [item for node in nodes if (item := self._item(node, region, category))]
        if not items:
            for card in extract_dom_cards(html, f"https://{self.host}/"):
                node = {**card, "id": card["product_id"], "name": card["title"]}
                item = self._item(node, region, category)
                if item:
                    items.append(item)
        unique = {item.url.split("?")[0]: item for item in reversed(items)}
        return list(reversed(unique.values()))[:limit]

    def page_nodes(self, html: str) -> list[dict]:
        return [node for data in extract_embedded_json(html) for node in find_products_in_json(data)]

    def _item(self, node: dict, region: str, category: str) -> ProductItem | None:
        title = clean_text(_first_text(node, ("name", "title", "modelName")))
        link = _first_text(node, ("url", "link", "productUrl", "href"))
        url = normalize_url(link, f"https://{self.host}/") if link else ""
        # Links that lead elsewhere (ads, other sites) are not offers of this marketplace.
        hostname = urlparse(url).hostname or ""
        if not title or not (hostname == self.host or hostname.endswith("." + self.host)):
            return None
        image = _first_text(node, ("picture", "image", "imageUrl"))
        brand: Any = node.get("brand")
        return ProductItem(
            source=self.source,
            sourceType="marketplace",
            realSourceHost=self.host,
            title=title[:300],
            brand=clean_text(brand.get("name") if isinstance(brand, dict) else brand),
            productId=str(node.get("id") or node.get("productId") or ""),
            price=node_price(node),
            url=url,
            mainImage=normalize_url(image, url) if image else "",
            category=category,
            region=region,
            geo=default_geo(region),
            characteristics=extract_characteristics_from_json(node, limit=40),
        )


class WildberriesParser(MarketplaceParser):
    source = "wildberries"
    host = "wildberries.ru"
    search_template = "https://www.wildberries.ru/catalog/0/search.aspx?search={q}"


class OzonParser(MarketplaceParser):
    source = "ozon"
    host = "ozon.ru"
    search_template = "https://www.ozon.ru/search/?text={q}"


class YandexMarketParser(MarketplaceParser):
    source = "yandex_market"
    host = "market.yandex.ru"
    search_template = "https://market.yandex.ru/search?text={q}&lr={region_id}"
    region_ids = {"москва": 213, "санкт-петербург": 2, "новосибирск": 65, "екатеринбург": 54}

    def search_url(self, query: str, region: str) -> str:
        region_id = self.region_ids.get((region or "").lower(), 213)
        return self.search_template.format(q=quote_plus(query), region_id=region_id)

    def page_nodes(self, html: str) -> list[dict]:
        # Data blocks that the server renders into the page itself.
        return extract_ym_apiary_products(html) or super().page_nodes(html)
