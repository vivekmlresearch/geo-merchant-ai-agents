"""Real ADK Runner, tools, AG-UI stream and A2A server with a scripted model (no API key).

This checks the wiring, not Gemini's judgement; use `adk eval` for that.
"""
import asyncio
import sys
from pathlib import Path

import pytest

pytest.importorskip("google.adk")
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from google.adk.models import BaseLlm, LlmResponse  # noqa: E402
from google.genai import types  # noqa: E402

from geo_agent.agent import root_agent  # noqa: E402
from geo_agent.services import protect  # noqa: E402

QUESTION = "Why is westminster traffic bad and what should we do?"


class Scripted(BaseLlm):
    model: str = "scripted"

    async def generate_content_async(self, llm_request, stream=False):
        done = [p.function_response.name for c in llm_request.contents for p in c.parts or []
                if p.function_response]
        if "road_congestion" in done:
            part = types.Part(text="North corridor is the worst. (Synthetic demo data.)")
        elif "road_congestion" in llm_request.tools_dict:
            part = types.Part(function_call=types.FunctionCall(name="road_congestion", args={"area": "westminster"}))
        else:
            part = types.Part(function_call=types.FunctionCall(name="transfer_to_agent",
                                                               args={"agent_name": "roads_agent"}))
        yield LlmResponse(content=types.Content(role="model", parts=[part]),
                          usage_metadata=types.GenerateContentResponseUsageMetadata(
                              prompt_token_count=100, candidates_token_count=10))


@pytest.fixture(autouse=True)
def scripted(monkeypatch):
    monkeypatch.setenv("GEO_AGENT_DEMO", "1")
    monkeypatch.setenv("USE_DECISIONS", "0")
    monkeypatch.setenv("AUTH_MODE", "none")
    for agent in [root_agent, *root_agent.sub_agents]:
        monkeypatch.setattr(agent, "model", Scripted())


def test_router_to_specialist_to_a2ui_surface():
    pytest.importorskip("fastapi")
    from server import agui
    from server.agent_runner import run_agent

    async def go():
        body = {"messages": [{"id": "1", "role": "user", "content": QUESTION}]}
        return [e async for e in agui.events(body, protect.MemoryStore(), run_agent, "u")]

    events = asyncio.run(go())
    assert events[-1]["type"] == "RUN_FINISHED"
    assert next(e for e in events if e.get("name") == "geo.usage")["value"] == {"input": 300, "output": 30}
    surface = next(e for e in events if e["type"] == "ACTIVITY_SNAPSHOT")["content"]["a2ui_operations"][0]
    data = surface["createSurface"]["dataModel"]
    assert data["layers"]["roads"] and data["answer"].startswith("North corridor")


def test_fastapi_endpoints(monkeypatch):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient

    from server.app import app

    with TestClient(app) as client:
        ok = client.post("/v1/agui", json={"messages": [{"id": "1", "role": "user", "content": QUESTION}]})
        assert ok.status_code == 200 and '"RUN_FINISHED"' in ok.text
        assert ok.headers["x-frame-options"] == "DENY"
        assert client.get("/").status_code == client.get("/v1/explain").status_code == 200
        assert client.post("/v1/agui", content=b"[1]").status_code == 400
        monkeypatch.setenv("APP_CHECK", "1")
        assert client.post("/v1/agui", json={}).status_code == 401


def test_a2a_card_auth_and_message(monkeypatch):
    pytest.importorskip("a2a")
    from starlette.testclient import TestClient

    from server.a2a_app import app

    message = {"jsonrpc": "2.0", "id": "1", "method": "SendMessage", "params": {"message": {
        "messageId": "m1", "role": "ROLE_USER", "parts": [{"text": QUESTION}]}}}
    with TestClient(app) as client:
        assert client.get("/.well-known/agent-card.json").json()["name"] == "geo_router"
        reply = client.post("/", json=message, headers={"A2A-Version": "1.0"})
        assert reply.status_code == 200 and "North corridor" in reply.text
        monkeypatch.setenv("AUTH_MODE", "firebase")
        assert client.post("/", json=message).status_code == 401
