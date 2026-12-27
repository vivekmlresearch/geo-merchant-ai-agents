import asyncio
import json

import httpx
import pytest

from geo_agent.services import live_places, orchestrator, protect
from server import a2ui


@pytest.fixture(autouse=True)
def live(monkeypatch):
    monkeypatch.setenv("GEO_AGENT_DEMO", "0")
    monkeypatch.setenv("USE_DECISIONS", "0")
    monkeypatch.setenv("GOOGLE_PLACES_SERVER_KEY", "test-only")


@pytest.mark.parametrize("question", ["Find cafes in Pune", "What coffee shops are nearby?"])
def test_direct_and_agent(monkeypatch, question):
    calls = []

    async def agent(*args):
        calls.append("agent")
        return {"answer": "discard", "evidence": [
            {"search_local_businesses": live_places.search_local_businesses("cafes in Pune")}]}

    async def send(client, request, **kwargs):
        assert request.url == live_places.URL
        assert request.headers["X-Goog-Api-Key"] == "test-only"
        assert json.loads(request.content)["textQuery"] == "cafes in Pune"
        calls.append("google")
        return httpx.Response(200, request=request, json={"places": [
            {"displayName": {"text": "Fixture"}, "id": "id", "location": {"latitude": 18, "longitude": 73}}]})

    monkeypatch.setattr(httpx.AsyncClient, "send", send)
    store = protect.MemoryStore()
    result = asyncio.run(orchestrator.answer(question, store, agent, "user"))
    assert calls == (["google"] if question.startswith("Find") else ["agent", "google"])
    assert result["layers"]["businesses"][0]["geometry"]["coordinates"] == [73, 18]
    assert "test-only" not in json.dumps(a2ui.surface("a", result, []))
    assert not store.data


@pytest.mark.parametrize("status", [200, 403, 429, 503])
def test_empty_or_failure(monkeypatch, status):
    async def send(client, request, **kwargs):
        return httpx.Response(status, request=request, json={})
    monkeypatch.setattr(httpx.AsyncClient, "send", send)
    result = asyncio.run(live_places.search("cafes in Pune"))
    assert result["layers"] == {}
    assert ("no matches" if status == 200 else "unavailable") in result["answer"]


def test_no_key(monkeypatch):
    monkeypatch.delenv("GOOGLE_PLACES_SERVER_KEY")
    result = asyncio.run(live_places.search("cafes in Pune"))
    assert "server key" in result["answer"] and not result["layers"]
    assert not live_places.parse("Find utility pole observations in San Francisco")


def test_validate_places(monkeypatch):
    async def send(client, request, **kwargs):
        good = {"id": "x", "displayName": {"text": "Bakery"}, "location": {"latitude": 12, "longitude": 75}}
        return httpx.Response(200, request=request, json={"places": [
            good, good, good | {"id": "y", "location": {"latitude": 99, "longitude": 75}},
            good | {"id": ""}, good | {"id": "z", "location": {"latitude": True, "longitude": 0}}]})
    monkeypatch.setattr(httpx.AsyncClient, "send", send)
    result = asyncio.run(live_places.search("cafes in Pune"))
    assert len(result["layers"]["businesses"]) == 1
