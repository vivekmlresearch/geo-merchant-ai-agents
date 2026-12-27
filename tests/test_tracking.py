"""Agent tracking on the real ADK runner with a scripted model."""
import asyncio

import pytest

pytest.importorskip("google.adk")
from google.adk.runners import InMemoryRunner  # noqa: E402

from geo_agent import trace  # noqa: E402
from geo_agent.agent import root_agent  # noqa: E402
from geo_agent.services import protect  # noqa: E402
from geo_agent.tracking import tracked  # noqa: E402
from test_adk import QUESTION, Scripted, scripted  # noqa: E402,F401


class Broken(Scripted):
    async def generate_content_async(self, llm_request, stream=False):
        raise RuntimeError("secret detail")
        yield


class Slow(Scripted):
    async def generate_content_async(self, llm_request, stream=False):
        await asyncio.sleep(30)
        yield


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    from server import merchant

    monkeypatch.setenv("MERCHANT_DB_PATH", str(tmp_path / "runs.sqlite"))
    monkeypatch.delenv("MERCHANT_DATABASE", raising=False)
    yield
    merchant.local_db().close()
    merchant._local_db.cache_clear()


def test_handoff_tokens_and_tools():
    from server.agent_runner import run_agent

    async def go():
        token = trace.begin("Test")
        try:
            await run_agent(QUESTION, "u")
            return trace.snapshot()
        finally:
            trace.current.reset(token)

    run = asyncio.run(go())
    router, roads = run["executions"]
    assert (router["agent"], router["handoff"], router["status"]) == ("geo_router", "roads_agent", "completed")
    assert (roads["agent"], roads["parent"], roads["status"]) == ("roads_agent", router["id"], "completed")
    assert (router["models"], roads["models"]) == (1, 2)
    assert (roads["input"], roads["output"]) == (200, 20)
    assert [t["name"] for t in roads["tools"]] == ["road_congestion"]
    assert roads["ms"] >= router["ms"] + router["duration"]
    assert QUESTION not in str(run) and "westminster" not in str(run).lower()


def test_review_tracks_all_specialists():
    from server import review

    async def go():
        token = trace.begin("Test")
        try:
            data = dict(portfolio={}, profile={}, days=[], catalog={}, draft={}, target={}, forecast={})
            async for _ in review.execute(None, data):
                pass
            return trace.snapshot()
        finally:
            trace.current.reset(token)

    team, *members = asyncio.run(go())["executions"]
    assert team["agent"] == "merchantverse" and len(members) == 20
    assert all(m["parent"] == team["id"] and m["status"] == "completed" for m in members)


def test_console_runs_are_saved(workspace, monkeypatch):
    from server import ledger

    async def ask():
        await InMemoryRunner(app=tracked("geo_agent", root_agent)).run_debug(QUESTION, quiet=True)

    asyncio.run(ask())
    assert ledger.recent("local:127.0.0.1") == []  # opt-in only
    monkeypatch.setenv("GEO_TRACK_RUNS", "1")
    asyncio.run(ask())
    monkeypatch.setattr(root_agent.sub_agents[1], "model", Broken())
    with pytest.raises(RuntimeError):
        asyncio.run(ask())
    failed, ok = ledger.recent("local:127.0.0.1")
    assert ok["status"] == "completed" and ok["agents"] == ["geo_router", "roads_agent"]
    assert any(s["label"] == "Model tokens" and s["input"] == 300 for s in ok["steps"])
    assert failed["status"] == "failed" and failed["executions"][1]["status"] == "failed"
    assert failed["executions"][1]["error"] == "RuntimeError" and "secret" not in str(failed)


def test_cancelled_agent_is_interrupted(monkeypatch):
    from server.agent_runner import run_agent

    monkeypatch.setattr(root_agent, "model", Slow())

    async def go():
        token = trace.begin("Test")
        try:
            with pytest.raises(asyncio.TimeoutError):
                await asyncio.wait_for(run_agent(QUESTION, "u"), 0.5)
            return trace.snapshot()
        finally:
            trace.current.reset(token)

    row, = asyncio.run(go())["executions"]
    assert row["status"] == "interrupted" and row["duration"] > 0


def test_agent_chat_and_a2a_persist_executions(workspace):
    pytest.importorskip("a2a")
    from starlette.testclient import TestClient

    from server import ledger
    from server.a2a_app import app as a2a
    from server.app import app as web

    with TestClient(web) as client:
        client.post("/v1/agui", json={"messages": [{"id": "1", "role": "user", "content": QUESTION}]})
    message = {"jsonrpc": "2.0", "id": "1", "method": "SendMessage", "params": {"message": {
        "messageId": "m1", "role": "ROLE_USER", "parts": [{"text": QUESTION}]}}}
    with TestClient(a2a) as client:
        assert client.post("/", json=message, headers={"A2A-Version": "1.0"}).status_code == 200
    runs = {r["kind"]: r for r in ledger.recent("local:testclient")}
    for kind in ("Agent chat", "Agent-to-agent"):
        assert [e["agent"] for e in runs[kind]["executions"]] == ["geo_router", "roads_agent"], kind
