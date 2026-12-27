"""Expose the ADK agent to other agents over A2A.

    uvicorn server.a2a_app:app --port 8081
The agent card is public; every other request needs the same sign-in as the main API.
"""
import asyncio
import os

from google.adk.a2a.utils.agent_to_a2a import to_a2a
from google.adk.artifacts import InMemoryArtifactService
from google.adk.auth.credential_service.in_memory_credential_service import InMemoryCredentialService
from google.adk.memory import InMemoryMemoryService
from google.adk.runners import Runner
from google.adk.sessions import InMemorySessionService
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.responses import JSONResponse

from geo_agent.agent import root_agent
from geo_agent.commerce import CommerceRouter
from geo_agent.services.limiter import take
from geo_agent.services.protect import make_store
from geo_agent.tracking import tracked

from . import ledger
from .auth import AuthError, authenticate, check_app

CARD_PATHS = ("/.well-known/agent-card.json", "/.well-known/agent.json")
store = make_store()


async def guard(request, call_next):
    if request.method == "GET" and request.url.path in CARD_PATHS:
        return await call_next(request)
    try:
        await asyncio.to_thread(check_app, request.headers.get("x-firebase-appcheck"))
        uid = await asyncio.to_thread(authenticate, request.headers.get("authorization"),
                                      request.client.host if request.client else "")
    except AuthError as error:
        return JSONResponse({"detail": str(error)}, status_code=401)
    request.state.trace_uid = uid
    decision = await take(store, f"user:{uid}", int(os.getenv("REQUESTS_PER_MINUTE", "20")), cost=4)
    if not decision:
        return JSONResponse({"detail": "Rate limit reached"}, status_code=429,
                            headers={"Retry-After": str(decision.retry_after)})
    return await call_next(request)


agent = (CommerceRouter(name="merchantverse", description="Local merchant decision guidance")
         if os.getenv("MV_LOCAL_ONLY") == "1" else root_agent)
# The services to_a2a would create itself, plus agent tracking.
runner = Runner(app=tracked(agent.name, agent), artifact_service=InMemoryArtifactService(),
                session_service=InMemorySessionService(), memory_service=InMemoryMemoryService(),
                credential_service=InMemoryCredentialService())
app = to_a2a(agent, runner=runner, host=os.getenv("A2A_HOST", "localhost"),
             port=int(os.getenv("A2A_PORT", "8081")), protocol=os.getenv("A2A_PROTOCOL", "http"))
app.add_middleware(BaseHTTPMiddleware, dispatch=guard)
app.add_middleware(ledger.Middleware, a2a=True)
