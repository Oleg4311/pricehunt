"""Write the snapshot used by the static demo of the frontend.

Runs the real search pipeline in demo mode (synthetic data, no network).

    cd backend && python -m scripts.export_demo          # rewrite the snapshot
    cd backend && python -m scripts.export_demo --check  # fail if it is stale
"""
from __future__ import annotations

import asyncio
import json
import os
import sys
from pathlib import Path

from app.demo.source import load_demo_data
from app.parsers.service import search_products

TARGET = Path(__file__).resolve().parents[2] / "frontend" / "src" / "demo" / "responses.json"


async def build_snapshot() -> dict:
    os.environ["DEMO_MODE"] = "1"
    queries = load_demo_data()["queries"]
    responses = {}
    for query in queries:
        # "clothes" is only a hint: the query itself decides the category.
        responses[query] = await search_products(query, "clothes", "Москва", 10)
    return {"queries": queries, "responses": responses}


def render(snapshot: dict) -> str:
    return json.dumps(snapshot, ensure_ascii=False, indent=1) + "\n"


def main() -> int:
    text = render(asyncio.run(build_snapshot()))
    if "--check" in sys.argv:
        if not TARGET.exists() or TARGET.read_text(encoding="utf-8") != text:
            print("The demo snapshot is stale: run `python -m scripts.export_demo`.")
            return 1
        print("The demo snapshot is up to date.")
        return 0
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    TARGET.write_text(text, encoding="utf-8", newline="\n")
    print(f"Written: {TARGET}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
