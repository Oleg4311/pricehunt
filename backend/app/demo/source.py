"""Demo mode: synthetic offers instead of live sources.

Set DEMO_MODE=1 to run the whole search pipeline (query normalization, relevance
scoring, ranking, grouping) without any network request. Every product, price and
shop in ``offers.json`` is invented; the links point to example.com.
"""
from __future__ import annotations

import json
import os
from functools import lru_cache
from pathlib import Path
from typing import Any

from app.parsers.common import ProductItem, SourceResult, default_geo

DEMO_NOTICE = "Демо-режим: товары, цены и продавцы вымышлены, запросы к площадкам не выполняются."
DEMO_COLLECTED_AT = "2026-01-01T00:00:00+00:00"
_DATA_FILE = Path(__file__).with_name("offers.json")


def demo_mode() -> bool:
    return os.getenv("DEMO_MODE", "").strip().lower() in {"1", "true", "yes"}


@lru_cache(maxsize=1)
def load_demo_data() -> dict[str, Any]:
    return json.loads(_DATA_FILE.read_text(encoding="utf-8"))


def demo_suggestions(query: str) -> list[str]:
    needle = (query or "").lower()
    return [value for value in load_demo_data()["queries"] if needle in value.lower()]


async def run_demo_source(
    source: str, query: str, expanded: list[str], category: str, region: str, limit: int
) -> SourceResult:
    data = load_demo_data()
    unavailable = data.get("unavailable", {}).get(category, {}).get(source)
    if unavailable:
        return SourceResult(source, unavailable["status"], errorReason=unavailable["reason"], diagnostics={"demo": True})

    # An offer is shown only if one of its keywords occurs in the query.
    words = set(query.lower().split())
    items = []
    for offer in data["offers"]:
        if offer["source"] != source or offer["category"] != category:
            continue
        if not words & set(offer["keywords"]):
            continue
        fields = {key: value for key, value in offer.items() if key != "keywords"}
        items.append(
            ProductItem(
                **fields,
                sourceType="runet" if source == "runet" else "marketplace",
                realSourceHost="example.com",
                currency="RUB",
                url=f"https://example.com/demo/{offer['productId']}",
                region=region,
                geo=default_geo(region),
                collectedAt=DEMO_COLLECTED_AT,
            )
        )
    return SourceResult(source, "ok" if items else "empty", len(items), "", items, diagnostics={"demo": True})
