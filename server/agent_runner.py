"""Run the ADK agent with shared, managed sessions when AGENT_ENGINE_ID is set."""
from geo_agent import trace
import logging
import os
import uuid

from google.adk.memory import InMemoryMemoryService, VertexAiMemoryBankService
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService, VertexAiSessionService
from google.genai import types

# The API returns map layers as JSON, so no HTML artifacts or local logs are needed.
os.environ.setdefault("GEO_SERVER_MODE", "1")

from geo_agent.agent import app, root_agent
from geo_agent.services.protect import with_retry
from geo_agent.tools.common import collect_layers

log = logging.getLogger("geo")
APP = os.getenv("AGENT_ENGINE_ID") or "geo_agent"
sessions = (VertexAiSessionService(project=os.environ["GOOGLE_CLOUD_PROJECT"],
                                   location=os.getenv("REGION", "us-central1"),
                                   agent_engine_id=APP)
            if os.getenv("AGENT_ENGINE_ID") else InMemorySessionService())
# Memory across sessions, scoped by user id. Off unless MEMORY_BANK=1.
memory = None
if os.getenv("MEMORY_BANK") == "1":
    memory = (VertexAiMemoryBankService(project=os.environ["GOOGLE_CLOUD_PROJECT"],
                                        location=os.getenv("REGION", "us-central1"), agent_engine_id=APP)
              if os.getenv("AGENT_ENGINE_ID") else InMemoryMemoryService())
runner = Runner(app_name=APP, app=app, session_service=sessions, memory_service=memory)


async def remember(events: list, user: str) -> None:
    """Store only what the user typed: tool results can hold Google Maps content, which is not kept."""
    typed = [e for e in events if e.author == "user"]
    if memory is None or not typed:
        return
    try:
        await memory.add_events_to_memory(app_name=APP, user_id=user, events=typed)
    except Exception:
        log.warning("Memory write failed", exc_info=True)


async def run_agent(text: str, user: str, session_id: str = None) -> dict:
    async def once():
        sid = session_id
        # Lookups are scoped to the authenticated user, so ids cannot read others' sessions.
        if not sid or not await sessions.get_session(app_name=APP, user_id=user, session_id=sid):
            sid = (await sessions.create_session(app_name=APP, user_id=user)).id
        answer, evidence, usage = [], [], {"input": 0, "output": 0}
        message = types.Content(role="user", parts=[types.Part(text=text)])
        async for event in runner.run_async(user_id=user, session_id=sid, new_message=message):
            if event.author and event.author != "user":
                trace.mark("agent", event.author)
            if getattr(event, "error_code", None):
                raise RuntimeError(f"{event.error_code}: {event.error_message}")
            if meta := getattr(event, "usage_metadata", None):
                if not event.partial:
                    usage["input"] += meta.prompt_token_count or 0
                    usage["output"] += (meta.candidates_token_count or 0) + (meta.thoughts_token_count or 0)
            for response in event.get_function_responses():
                evidence.append({response.name: response.response})
            if event.is_final_response() and event.content and event.content.parts:
                answer += [p.text for p in event.content.parts if p.text]
        session = await sessions.get_session(app_name=APP, user_id=user, session_id=sid)
        await remember([e for e in session.events if e.author == "user"][-1:], user)
        trace.mark("usage", "Model tokens", **usage)
        return {"answer": "\n".join(answer), "layers": collect_layers(session.state),
                "evidence": evidence, "session_id": sid, "usage": usage}

    return await with_retry(once)
