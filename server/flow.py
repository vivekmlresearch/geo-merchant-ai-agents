"""Live agent graph. Streams each ADK event as it happens, in one shape for two sources.

geo:  the Gemini agents, run by the ADK console process (scripts/adk_web.py) on loopback.
team: the local merchant specialists, run here with rules and no model.
Local workspace only: the ADK console has no sign-in and events include tool arguments.
"""
import asyncio
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Literal

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import StreamingResponse
from google.adk.tools.skill_toolset import SkillToolset
from pydantic import BaseModel, Field

from geo_agent import commerce, trace
from . import ledger, simulation, twin

ROOT = Path(__file__).resolve().parents[1]
APP, USER = "geo_agent", "user"
SKILL_TOOLS = ["list_skills", "load_skill", "load_skill_resource", "run_skill_script"]
# scripts/local.py forces these off for the portal. The console must read geo_agent/.env instead.
PORTAL_ONLY = ("MV_LOCAL_ONLY MV_BATCH GEO_AGENT_DEMO AUTH_MODE REQUIRE_SUBSCRIPTION OTEL_TO_CLOUD USE_DECISIONS "
               "APP_CHECK REDIS_URL AGENT_ENGINE_ID MEMORY_BANK GEO_MCP MV_ALLOW_GEMINI GOOGLE_MAPS_API_KEY "
               "GOOGLE_PLACES_SERVER_KEY GEO_SERVER_MODE").split()


def port():
    return int(os.getenv("GEO_ADK_PORT", "8001"))


def console():
    return f"http://127.0.0.1:{port()}"


def graph(root):
    """Agents and the tools each one can call. Skill tools share one node, as in the ADK console."""
    agents = []

    def visit(agent, parent=None):
        tools = []
        for tool in getattr(agent, "tools", []):
            name = "skills" if isinstance(tool, SkillToolset) else getattr(tool, "name", None) or getattr(
                tool, "__name__", type(tool).__name__)
            if name != "preload_memory":  # runs before the model and emits no event
                tools.append(name)
        agents.append(dict(name=agent.name, parent=parent, about=agent.description, tools=tools))
        for child in agent.sub_agents:
            visit(child, agent.name)
    visit(root)
    return agents


def team_graph():
    return [dict(name="merchantverse", parent=None, about="Picks the specialists for a question.", tools=[])] + [
        dict(name=k.replace("-", "_") + "_agent", parent="merchantverse", about=commerce.guidance(k), tools=[])
        for k in commerce.ROLES]


def preview(value, limit=1500):
    text = value if isinstance(value, str) else json.dumps(value, indent=1, default=str)
    return text if len(text) <= limit else text[:limit] + f"\n... {len(text) - limit} more characters"


def steps(event):
    """One ADK event (its JSON form) as display steps, in order."""
    if event.get("error") or event.get("errorCode"):
        text = event.get("error") or f"{event['errorCode']}: {event.get('errorMessage', '')}"
        return [dict(type="error", agent=event.get("author"), text=preview(text, 600))]
    if event.get("partial") or event.get("author") == "user":
        return []
    base = dict(agent=event.get("author"), at=event.get("timestamp"))
    actions, out = event.get("actions") or {}, []
    for part in (event.get("content") or {}).get("parts") or []:
        if call := part.get("functionCall"):
            out.append(dict(base, type="call", tool=call["name"], detail=preview(call.get("args") or {})))
        elif reply := part.get("functionResponse"):
            result = reply.get("response")
            failed = isinstance(result, dict) and (result.get("status") == "error" or "error" in result)
            out.append(dict(base, type="result", tool=reply["name"], ok=not failed, detail=preview(result),
                            to=actions.get("transferToAgent") if reply["name"] == "transfer_to_agent" else None))
        elif part.get("text") and not part.get("thought"):
            out.append(dict(base, type="text", text=part["text"][:8000]))
    if state := actions.get("stateDelta"):
        out.append(dict(base, type="state", state={k: preview(v, 400) for k, v in state.items()}))
    if out and (usage := event.get("usageMetadata")):
        out[0]["tokens"] = [usage.get("promptTokenCount") or 0,
                            (usage.get("candidatesTokenCount") or 0) + (usage.get("thoughtsTokenCount") or 0)]
    return out


def sse(row):
    return f"data: {json.dumps(row, default=str)}\n\n"


async def ready():
    """True only when the process on the port is an ADK console serving geo_agent."""
    try:
        async with httpx.AsyncClient(timeout=2, trust_env=False) as client:
            apps = (await client.get(console() + "/list-apps")).json()
            return isinstance(apps, list) and APP in apps
    except (httpx.HTTPError, ValueError):
        return False


async def ask_geo(text, session):
    base = f"{console()}/apps/{APP}/users/{USER}/sessions"
    try:
        # A model turn can be quiet for a while, so only connecting has a short limit.
        async with httpx.AsyncClient(timeout=httpx.Timeout(180, connect=3), trust_env=False) as client:
            if session and (await client.get(f"{base}/{session}")).status_code != 200:
                session = None
            if not session:
                reply = await client.post(base, json={})
                reply.raise_for_status()
                session = reply.json()["id"]
            yield dict(type="start", session=session)
            body = dict(appName=APP, userId=USER, sessionId=session, streaming=False,
                        newMessage=dict(role="user", parts=[dict(text=text)]))
            async with client.stream("POST", console() + "/run_sse", json=body) as stream:
                stream.raise_for_status()
                async for line in stream.aiter_lines():
                    if line.startswith("data:"):
                        for row in steps(json.loads(line[5:])):
                            yield row
    except httpx.HTTPError as error:
        yield dict(type="error", agent=None, text=f"Lost the ADK runtime ({type(error).__name__}). Start it again.")
    yield dict(type="finish")


async def ask_team(text, uid):
    async with ledger.capture("Agent flow", {"trace_uid": uid}):
        yield dict(type="start", session=None)
        facts = await asyncio.to_thread(twin.context, uid)
        selected, agents, _ = commerce.specialists(text, facts)
        names = [a.name for a in agents]
        yield dict(type="route", agent="merchantverse", names=names, text="Topic match selected " + ", ".join(selected))
        async for event in commerce.stream(agents, text):
            for row in steps(event.model_dump(mode="json", by_alias=True, exclude_none=True)):
                yield row
        trace.mark("result", f"{len(names)} specialist responses")
    yield dict(type="finish")


class Question(BaseModel):
    app: Literal["geo", "team"]
    text: str = Field(min_length=3, max_length=500)
    session: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_-]{1,128}$")


def stop(app):
    process = getattr(app.state, "adk", None)
    if process and process.poll() is None:
        process.terminate()
    app.state.adk = None


def routes(user):
    router = APIRouter()

    def local(request: Request):
        if (not simulation.enabled() or request.client.host != "127.0.0.1"
                or request.url.hostname not in ("127.0.0.1", "localhost")):
            raise HTTPException(403, "Agent flow is available only on the local server. Start scripts/local.py.")
        if request.method == "POST" and request.headers.get("x-mv-control") != "local":
            raise HTTPException(403, "Local workspace only")

    @router.get("/v1/flow", dependencies=[Depends(local)])
    async def info(request: Request):
        from .agent_runner import root_agent
        process = getattr(request.app.state, "adk", None)
        up = await ready()
        return dict(ready=up, starting=bool(process and process.poll() is None and not up),
                    failed=bool(process and process.poll() is not None and not up),
                    console=f"{console()}/dev-ui/?app={APP}", skills=SKILL_TOOLS,
                    graphs=dict(geo=graph(root_agent), team=team_graph()))

    @router.post("/v1/flow/start", dependencies=[Depends(local)])
    async def start(request: Request):
        process = getattr(request.app.state, "adk", None)
        if not await ready() and not (process and process.poll() is None):
            env = {k: v for k, v in os.environ.items() if k not in PORTAL_ONLY}
            log = ROOT / "outputs/adk_console.log"
            log.parent.mkdir(exist_ok=True)
            with log.open("w") as out:
                request.app.state.adk = subprocess.Popen(
                    [sys.executable, str(ROOT / "scripts/adk_web.py"), "--port", str(port())],
                    cwd=ROOT, env=env, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT)
        return {"starting": True}

    @router.post("/v1/flow/ask", dependencies=[Depends(local)])
    async def ask(question: Question, uid=Depends(user)):
        if question.app == "geo" and not await ready():
            raise HTTPException(409, "Start the geo agents first.")
        rows = ask_geo(question.text, question.session) if question.app == "geo" else ask_team(question.text, uid)

        async def stream():
            async for row in rows:
                yield sse(row)
        return StreamingResponse(stream(), media_type="text/event-stream", headers={"X-Accel-Buffering": "no"})

    return router
