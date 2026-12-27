"""Live agent flow: event normalising, the local team stream, the ADK bridge and access rules."""
import json

import httpx
import pytest
from fastapi.testclient import TestClient

from server import app as server
from server import flow, ledger, merchant

LOCAL = {"x-mv-control": "local"}


@pytest.fixture
def client(tmp_path, monkeypatch):
    for key, value in dict(MV_LOCAL_ONLY="1", AUTH_MODE="none", MV_BATCH="0", REQUIRE_SUBSCRIPTION="0", GEO_ADK_PORT="1",
                           MERCHANT_DB_PATH=str(tmp_path / "flow.sqlite")).items():
        monkeypatch.setenv(key, value)
    monkeypatch.delenv("MERCHANT_DATABASE", raising=False)
    with TestClient(server.app, base_url="http://localhost", client=("127.0.0.1", 8888)) as c:
        yield c
    merchant.local_db().close()
    merchant._local_db.cache_clear()


def rows(response):
    return [json.loads(line[5:]) for line in response.text.splitlines() if line.startswith("data:")]


def test_steps_cover_every_event_kind():
    call = {"author": "geo_router", "usageMetadata": {"promptTokenCount": 9, "candidatesTokenCount": 2}, "content": {"parts": [
        {"functionCall": {"name": "transfer_to_agent", "args": {"agent_name": "roads_agent"}}}]}}
    assert flow.steps(call)[0]["tokens"] == [9, 2] and flow.steps(call)[0]["type"] == "call"
    moved = {"author": "geo_router", "actions": {"transferToAgent": "roads_agent"}, "content": {"parts": [
        {"functionResponse": {"name": "transfer_to_agent", "response": {"result": None}}}]}}
    assert flow.steps(moved)[0]["to"] == "roads_agent"
    broken = {"author": "a", "content": {"parts": [{"functionResponse": {"name": "t", "response": {"status": "error"}}}]}}
    assert flow.steps(broken)[0]["ok"] is False
    stored = flow.steps({"author": "a", "actions": {"stateDelta": {"layer_roads": ["x" * 5000]}}})[0]
    assert stored["type"] == "state" and len(stored["state"]["layer_roads"]) < 500
    assert flow.steps({"error": "boom"})[0]["type"] == "error"
    assert not flow.steps({"partial": True, "author": "a", "content": {"parts": [{"text": "x"}]}})
    assert not flow.steps({"author": "a", "content": {"parts": [{"text": "x", "thought": True}]}})


def test_graph_and_team_stream(client):
    info = client.get("/v1/flow").json()
    geo = {a["name"]: a for a in info["graphs"]["geo"]}
    assert not info["ready"] and geo["roads_agent"]["parent"] == "geo_router"
    assert {"road_congestion", "render_map", "skills"} <= set(geo["roads_agent"]["tools"])
    assert len(info["graphs"]["team"]) == 21
    out = rows(client.post("/v1/flow/ask", headers=LOCAL, json={"app": "team", "text": "What discount can I afford?"}))
    assert [r["type"] for r in out] == ["start", "route", "text", "text", "finish"]
    assert out[1]["names"] == [out[2]["agent"], out[3]["agent"]] == ["pricing_agent", "cfo_agent"]
    saved = ledger.recent("local:127.0.0.1")[0]
    assert saved["kind"] == "Agent flow" and len(saved["executions"]) == 3 and "afford" not in str(saved)


def test_access_is_local_only(client, monkeypatch):
    body = {"app": "team", "text": "What discount can I afford?"}
    assert client.post("/v1/flow/ask", json=body).status_code == 403
    assert client.post("/v1/flow/start").status_code == 403
    assert client.post("/v1/flow/ask", headers=LOCAL, json={**body, "app": "geo"}).status_code == 409
    assert client.post("/v1/flow/ask", headers=LOCAL, json={**body, "session": "../../x"}).status_code == 422
    monkeypatch.setenv("MV_LOCAL_ONLY", "0")
    assert client.get("/v1/flow").status_code == 403


def test_start_launches_once_without_portal_overrides(client, tmp_path, monkeypatch):
    started = []

    class Fake:
        def __init__(self, args, env, **_):
            started.append((args, env))

        def poll(self):
            return None

        def terminate(self):
            started.append("stopped")

    monkeypatch.setattr(flow, "ROOT", tmp_path)
    monkeypatch.setattr(flow.subprocess, "Popen", Fake)
    for _ in range(2):
        assert client.post("/v1/flow/start", headers=LOCAL).is_success
    (args, env), = started
    assert args[-2:] == ["--port", "1"] and "MV_LOCAL_ONLY" not in env and "GEO_AGENT_DEMO" not in env
    assert client.get("/v1/flow").json()["starting"]
    flow.stop(server.app)
    assert started[-1] == "stopped"


def test_geo_bridge_streams_in_order_and_reports_loss(client, monkeypatch):
    sent = []

    def handler(request):
        sent.append(request.url.path)
        if request.url.path == "/list-apps":
            return httpx.Response(200, json=["geo_agent"])
        if request.url.path.endswith("/sessions/old"):
            return httpx.Response(404)
        if request.url.path.endswith("/sessions"):
            return httpx.Response(200, json={"id": "s1"})
        if json.loads(request.content)["newMessage"]["parts"][0]["text"] == "break it":
            raise httpx.ReadError("gone")
        events = [{"author": "geo_router", "content": {"parts": [{"functionCall": {"name": "transfer_to_agent", "args": {}}}]}},
                  {"author": "roads_agent", "content": {"parts": [{"text": "Done."}]}}]
        return httpx.Response(200, text="".join(f"data: {json.dumps(e)}\n\n" for e in events))

    real = httpx.AsyncClient
    monkeypatch.setattr(flow.httpx, "AsyncClient", lambda **k: real(transport=httpx.MockTransport(handler)))
    out = rows(client.post("/v1/flow/ask", headers=LOCAL, json={"app": "geo", "text": "Traffic?", "session": "old"}))
    assert [r["type"] for r in out] == ["start", "call", "text", "finish"] and out[0]["session"] == "s1"
    out = rows(client.post("/v1/flow/ask", headers=LOCAL, json={"app": "geo", "text": "break it"}))
    assert [r["type"] for r in out] == ["start", "error", "finish"]
