import asyncio
import logging
import time
from typing import Any

from app.demo.source import DEMO_NOTICE, demo_mode, run_demo_source
from app.parsers.common import SOURCE_KEYS, SourceResult, calculate_completeness, calculate_relevance, relevance_breakdown
from app.parsers.ml_ranker import rank_items
from app.parsers.marketplaces import OzonParser, WildberriesParser, YandexMarketParser
from app.parsers.query_normalizer import detect_category_from_query, expand_query, normalize_query
from app.parsers.runet import RunetParser, _resolve_category

logger = logging.getLogger(__name__)

PARSERS = {
    "wildberries": WildberriesParser,
    "ozon": OzonParser,
    "yandex_market": YandexMarketParser,
    "runet": RunetParser,
}

HEALTH: dict[str, dict[str, Any]] = {
    source: {"source": source, "status": "unknown", "lastError": "", "lastLatencyMs": 0, "lastItemsCount": 0}
    for source in SOURCE_KEYS
}

_ALL_SOURCES = ("wildberries", "ozon", "yandex_market", "runet")
CATEGORY_SOURCES = {
    "clothes": _ALL_SOURCES,
    "tires": _ALL_SOURCES,
    "office": _ALL_SOURCES,
}

async def _run_source(source: str, query: str, category: str, region: str, limit: int) -> SourceResult:
    """One attempt per source: a refusal or a failure is reported as it is."""
    started = time.perf_counter()
    try:
        parser = PARSERS[source]()
        result = await asyncio.wait_for(parser.search(query, region=region, limit=limit, category=category), timeout=75)
    except asyncio.TimeoutError:
        result = SourceResult(source, "error", errorReason="source timeout > 75s")
    except Exception as exc:
        logger.info("[%s] failed", source, exc_info=True)
        result = SourceResult(source, "error", errorReason=f"source failed: {type(exc).__name__}")
    HEALTH[source] = {
        "source": source,
        "status": result.status,
        "lastError": result.errorReason,
        "lastLatencyMs": int((time.perf_counter() - started) * 1000),
        "lastItemsCount": len(result.items),
    }
    return result


def _postprocess(result: SourceResult, normalized: str, limit: int) -> SourceResult:
    cleaned = []
    for item in result.items:
        item.relevanceScore = calculate_relevance(normalized, item)
        item.completenessScore = calculate_completeness(item)
        item.relevanceDetails = relevance_breakdown(normalized, item)
        if not item.title or not item.url:
            continue
        if item.relevanceScore < 0.03 and len(normalized) >= 3:
            continue
        cleaned.append(item)
    cleaned.sort(key=lambda x: (-x.relevanceScore, -x.completenessScore, x.price or 10**12))
    result.items = cleaned[:limit]
    result.count = len(result.items)
    if result.status == "ok" and not result.items:
        result.status = "empty"
    return result


async def search_products(query: str, category: str, region: str, limit: int = 10) -> dict[str, Any]:
    category = _resolve_category(category)
    # Auto-detect category from query keywords; overrides provided category when
    # signal is unambiguous (e.g. "ноутбук" with category="clothes" → "office").
    detected = detect_category_from_query(query)
    if detected and detected != category:
        category = detected
    normalized = normalize_query(query, category)
    expanded = expand_query(normalized, category)
    limit = max(1, min(int(limit or 10), 30))

    demo = demo_mode()
    active_sources = CATEGORY_SOURCES.get(category, SOURCE_KEYS)
    tasks = {
        source: asyncio.create_task(
            run_demo_source(source, normalized, expanded, category, region, limit)
            if demo
            else _run_source(source, normalized, category, region, limit)
        )
        for source in active_sources
    }
    done, pending = await asyncio.wait(tasks.values(), timeout=85)
    for task in pending:
        task.cancel()
    if pending:
        await asyncio.gather(*pending, return_exceptions=True)

    raw_by_source: dict[str, SourceResult] = {}
    for source in SOURCE_KEYS:
        task = tasks.get(source)
        if not task:
            raw_by_source[source] = SourceResult(
                source,
                "skipped",
                errorReason=f"source is not used for category '{category}'",
                diagnostics={"category": category},
            )
        elif task in done and not task.cancelled():
            value = task.result()
            raw_by_source[source] = value if isinstance(value, SourceResult) else SourceResult(source, "error", errorReason=str(value))
        else:
            raw_by_source[source] = SourceResult(source, "error", errorReason="global timeout > 85s")

    raw = [raw_by_source[source] for source in SOURCE_KEYS]

    groups = {}
    all_items = []
    for source, result in zip(SOURCE_KEYS, raw, strict=True):
        result = _postprocess(result, normalized, limit)
        groups[source] = result.to_group()
        all_items.extend(result.items)

    prices = [item.price for item in all_items if item.price]
    recommended = rank_items(all_items, normalized)
    return {
        "demoMode": demo,
        "demoNotice": DEMO_NOTICE if demo else "",
        "query": query,
        "normalizedQuery": normalized,
        "expandedQueries": expanded,
        "region": region,
        "category": category,
        "groups": groups,
        "recommended": recommended,
        "summary": {
            "totalFound": len(all_items),
            "minPrice": min(prices) if prices else 0,
            "maxPrice": max(prices) if prices else 0,
            "sourcesUsed": [source for source, group in groups.items() if group["count"] > 0],
        },
    }


def parsers_health() -> list[dict[str, Any]]:
    return [HEALTH[source] for source in SOURCE_KEYS]
