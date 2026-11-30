"""HTTP API in demo mode: the real pipeline on synthetic offers, no network."""
import asyncio

import pytest
from fastapi.testclient import TestClient

from app.demo.source import LIVE_WARNING, load_demo_data, run_demo_source
from app.main import app
from scripts.export_demo import TARGET, build_snapshot, render


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "1")
    return TestClient(app)


@pytest.mark.parametrize(("value", "demo"), [(None, True), ("", True), ("1", True), ("off", True), ("0", False)])
def test_demo_is_the_default_and_live_mode_needs_an_explicit_zero(monkeypatch, value, demo):
    if value is None:
        monkeypatch.delenv("DEMO_MODE", raising=False)
    else:
        monkeypatch.setenv("DEMO_MODE", value)
    assert TestClient(app).get("/api/health").json()["demoMode"] is demo


@pytest.mark.parametrize(("value", "warned"), [("1", False), ("0", True)])
def test_live_mode_warns_at_startup(monkeypatch, caplog, value, warned):
    monkeypatch.setenv("DEMO_MODE", value)
    with TestClient(app):
        pass
    assert (LIVE_WARNING in caplog.messages) is warned


@pytest.mark.parametrize("query", load_demo_data()["queries"])
def test_every_demo_query_returns_labelled_synthetic_offers(client, query):
    body = client.post("/api/search", json={"query": query}).json()
    assert body["demoMode"] is True and "вымышлены" in body["demoNotice"]
    items = [item for group in body["groups"].values() for item in group["items"]]
    assert len(items) >= 3
    assert all(item["url"].startswith("https://example.com/demo/") for item in items)
    assert all("(пример)" in item["title"] for item in items)
    assert body["summary"]["totalFound"] == len(items) == len(body["recommended"])
    scores = [item["mlScore"] for item in body["recommended"]]
    assert scores == sorted(scores, reverse=True)


def test_demo_shows_an_unavailable_source(client):
    body = client.get("/api/search", params={"q": "шины 205/55 R16"}).json()
    assert body["groups"]["ozon"]["status"] == "blocked"
    assert body["category"] == "tires"


def test_demo_does_not_mix_unrelated_offers(client):
    body = client.post("/api/search", json={"query": "ноутбук"}).json()
    titles = [item["title"] for item in body["recommended"]]
    assert titles and all("Ноутбук" in title for title in titles)
    assert client.post("/api/search", json={"query": "велосипед"}).json()["summary"]["totalFound"] == 0


def test_demo_source_selects_offers_by_keyword():
    def titles(query):
        result = asyncio.run(run_demo_source("wildberries", query, [query], "office", "Москва", 10))
        return [item.title for item in result.items]

    assert titles("лазерный принтер") == ["Лазерный принтер Печатник М100 (пример)"]
    assert titles("степлер") == []


def test_demo_suggestions_stay_local(client):
    body = client.get("/api/search/suggest", params={"q": "ноут"}).json()
    assert body["source"] == "demo" and "ноутбук" in body["suggestions"]


@pytest.mark.parametrize("payload", [{"query": "a"}, {"query": "ноутбук", "limit": 31}, {}])
def test_invalid_requests_are_rejected(client, payload):
    assert client.post("/api/search", json=payload).status_code == 422


def test_static_demo_snapshot_is_up_to_date(monkeypatch):
    monkeypatch.setenv("DEMO_MODE", "1")
    snapshot = asyncio.run(build_snapshot())
    assert TARGET.read_text(encoding="utf-8") == render(snapshot)
