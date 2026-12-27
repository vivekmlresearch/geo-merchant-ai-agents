"""Production API: text, voice, live audio, translation and photo verification."""
import asyncio
import json
import logging
import os
import uuid
from pathlib import Path

from fastapi import Depends, FastAPI, File, HTTPException, Request, UploadFile, WebSocket
from fastapi.responses import JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from geo_agent.services import orchestrator, verify, voice
from geo_agent.services.limiter import take
from geo_agent.services.protect import make_store

from . import agui, explain, telemetry, merchant, twin, ledger, review, simulation, portfolio, evaluation, flow
from geo_agent import trace
from .agent_runner import root_agent, run_agent
from .auth import AuthError, authenticate, check_app

log = logging.getLogger("geo")
if os.getenv("GOOGLE_PLACES_SERVER_KEY") and os.getenv("GOOGLE_PLACES_SERVER_KEY") == os.getenv("GOOGLE_MAPS_API_KEY"):
    raise RuntimeError("Use separate Maps browser and Places server keys")
if os.getenv("K_SERVICE") and os.getenv("GEO_AGENT_DEMO") != "0":
    raise RuntimeError("Cloud Run requires explicit live mode (GEO_AGENT_DEMO=0)")
telemetry.setup()
from contextlib import asynccontextmanager


async def daily_forecast():
    from geo_agent.batch import refresh
    while True:
        try:
            async with ledger.capture("Demand batch", {"trace_uid": "local:127.0.0.1"}):
                trace.mark("source", "Daily units sold")
                result = await asyncio.to_thread(refresh, "local:127.0.0.1")
                trace.mark("result", result.get("engine", "Waiting for 14 consecutive days"), tech=[30] if result.get("engine","").startswith("TimesFM") else [])
        except Exception as error:
            log.warning("Batch forecast unavailable (%s)", type(error).__name__)
        await asyncio.sleep(86400)


@asynccontextmanager
async def lifespan(app):
    app.state.lab = simulation.Lab()
    app.state.schedule = None
    app.state.schedule_status = "Off"
    worker = asyncio.create_task(app.state.lab.loop()) if simulation.enabled() else None
    batch = None
    if os.getenv("MV_BATCH") == "1" and os.getenv("AUTH_MODE") == "none" and not os.getenv("K_SERVICE"):
        batch = asyncio.create_task(daily_forecast())
    try:
        yield
    finally:
        flow.stop(app)
        if app.state.schedule:
            app.state.schedule.cancel()
            await asyncio.gather(app.state.schedule, return_exceptions=True)
        if worker:
            worker.cancel()
            await asyncio.gather(worker, return_exceptions=True)
        if batch:
            batch.cancel()
            await asyncio.gather(batch, return_exceptions=True)


app = FastAPI(title="Geo Agents", version="2.0", lifespan=lifespan)
app.add_api_route("/v1/simulation", simulation.endpoint, methods=["GET","POST"])
@app.get("/v1/specialists")
def specialist_directory():
    from geo_agent.commerce import ROLES, guidance, skill_revision
    return {key: dict(name=ROLES[key]["name"], partner=ROLES[key]["partner"], check=guidance(key), version=skill_revision(key))
            for key in review.ORDER}


@app.get("/v1/agent-map")
def agent_map():
    """Every agent this server can run and how work passes between them."""
    from geo_agent.commerce import ROLES
    geo = [dict(key=a.name, name=a.name.removesuffix("_agent").replace("_", " "), about=a.description,
                parent=a.parent_agent.name if a.parent_agent else None,
                tools=[getattr(t, "name", None) or getattr(t, "__name__", type(t).__name__) for t in a.tools])
           for a in [root_agent, *root_agent.sub_agents]]
    return {"team": [dict(key=k, name=ROLES[k]["name"], partner=ROLES[k]["partner"]) for k in review.ORDER], "geo": geo}


store = make_store()
LIMIT = int(os.getenv("REQUESTS_PER_MINUTE", "20"))
LIVE_SECONDS = int(os.getenv("LIVE_SESSION_SECONDS", "180"))
STATIC = Path(__file__).parent / "static"


SECURITY_HEADERS = {"X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY",
                    "Referrer-Policy": "strict-origin-when-cross-origin",
                    "Strict-Transport-Security": "max-age=31536000",
                    "Permissions-Policy": "camera=(), geolocation=(), microphone=(self)"}


@app.middleware("http")
async def security_headers(request: Request, call_next):
    if os.getenv("MV_LOCAL_ONLY") == "1" and request.url.path.startswith((
            "/v1/live", "/v1/voice", "/v1/transcribe", "/v1/verify-photo", "/v1/merchant/billing",
            "/v1/merchant/compare", "/v1/merchant/google", "/v1/merchant/stripe")):
        return JSONResponse({"detail": "External integrations are disabled in local mode."}, status_code=503)
    response = await call_next(request)
    response.headers.update(SECURITY_HEADERS)
    if request.url.path.startswith("/v1/"):
        response.headers["Cache-Control"] = "private, no-store"
    return response


async def identity(request: Request) -> str:
    try:
        await asyncio.to_thread(check_app, request.headers.get("x-firebase-appcheck"))
        uid = await asyncio.to_thread(authenticate, request.headers.get("authorization"),
                                      request.client.host if request.client else "")
    except AuthError as error:
        raise HTTPException(401, str(error))
    request.state.trace_uid = uid
    decision = await take(store, f"user:{uid}", LIMIT)
    if not decision:
        raise HTTPException(429, "Rate limit reached", headers={"Retry-After": str(decision.retry_after)})
    return uid


async def user(uid: str = Depends(identity)):
    await asyncio.to_thread(merchant.entitled, uid)
    return uid


app.add_middleware(ledger.Middleware)


@app.get("/v1/traces")
def traces(uid=Depends(identity)):
    return ledger.recent(uid)


async def scheduled_review(state, uid):
    while True:
        try:
            state.schedule_status = "Reviewing saved evidence"
            await twin.consume_plan(uid, store)
            async with ledger.capture("Hourly team review", {"trace_uid": uid}) as run:
                async for _ in review.execute(uid):
                    pass
                state.schedule_status = "Last review " + run["status"] + " at " + run["started"][:16] + " UTC"
        except HTTPException as exc:
            state.schedule_status = str(exc.detail)
        except Exception:
            log.exception("Scheduled review failed")
            state.schedule_status = "Review failed. Retrying in one hour."
        await asyncio.sleep(3600)


@app.post("/v1/schedule/{action}")
async def schedule(request: Request, action: str, uid=Depends(user)):
    if (not simulation.enabled() or request.client.host != "127.0.0.1"
            or request.url.hostname not in ("127.0.0.1","localhost")
            or request.headers.get("x-mv-control") != "local"):
        raise HTTPException(403, "Local workspace only")
    state = request.app.state
    if action == "start" and not state.schedule:
        state.schedule_status = "Starting"
        state.schedule = asyncio.create_task(scheduled_review(state, uid))
    elif action == "stop" and state.schedule:
        task = state.schedule
        state.schedule = None
        state.schedule_status = "Off"
        task.cancel()
        await asyncio.gather(task, return_exceptions=True)
    elif action not in ("start","stop"):
        raise HTTPException(400,"Unknown schedule action")
    return {"enabled": bool(state.schedule)}


@app.post("/v1/execute")
async def execute_all(request: Request, uid=Depends(user)):
    await twin.consume_plan(uid, store)

    async def stream():
        run = trace.current.get()
        yield json.dumps({"type": "start", "id": run["id"], "order": review.ORDER}) + "\n"
        try:
            async for row in review.execute(uid):
                yield json.dumps({"type": "result", "row": row}) + "\n"
        except Exception as error:
            trace.fail(type(error).__name__)
            log.error("Review failed, trace %s", run["id"])
        try:
            await ledger.persist(uid, trace.snapshot())
            request.state.trace_written = True
        except Exception:
            trace.fail("Trace storage unavailable")
            log.exception("Could not save team run %s", run["id"])
        yield json.dumps({"type": "finish", "run": trace.snapshot()}) + "\n"

    return StreamingResponse(stream(), media_type="application/x-ndjson",
                             headers={"X-Accel-Buffering": "no"})


app.include_router(portfolio.routes(user))
app.include_router(evaluation.routes(user))
app.include_router(flow.routes(user))
app.include_router(merchant.routes(identity, store))
app.include_router(twin.routes(identity, store))


class Ask(BaseModel):
    question: str = Field(min_length=3, max_length=500)
    session_id: str | None = Field(default=None, max_length=128)


@app.exception_handler(orchestrator.RateLimited)
async def rate_limited(request: Request, error: orchestrator.RateLimited):
    return JSONResponse({"detail": str(error)}, status_code=429, headers={"Retry-After": str(error.retry_after)})


@app.exception_handler(Exception)
async def unexpected(request: Request, error: Exception):
    ref = uuid.uuid4().hex[:8]
    log.exception("request failed ref=%s", ref)
    return JSONResponse({"detail": f"Something went wrong (ref {ref})"}, status_code=500)


@app.get("/config")
def config():
    # A Maps browser key is public by design; restrict it by referrer and API.
    local_only = os.getenv("MV_LOCAL_ONLY") == "1"
    return {"offline": local_only, "local": os.getenv("AUTH_MODE") == "none" and not os.getenv("K_SERVICE"),
            "firebaseKey": os.getenv("FIREBASE_WEB_KEY", ""),
            "project": os.getenv("GOOGLE_CLOUD_PROJECT", ""),
            "oauthClient": "" if local_only else os.getenv("GBP_CLIENT_ID", ""),
            "maps_key": "" if local_only else os.getenv("GOOGLE_MAPS_API_KEY", ""),
            "live": os.getenv("GEO_AGENT_DEMO") == "0",
            "places_configured": not local_only and bool(os.getenv("GOOGLE_PLACES_SERVER_KEY", "").strip())}


@app.get("/healthz")
def health():
    return {"ok": True}


async def _ask(question: str, uid: str, session_id: str = None):
    try:
        return await orchestrator.answer(question, store, run_agent, uid, session_id)
    except orchestrator.Blocked as error:
        raise HTTPException(400, str(error))


@app.post("/v1/ask")
async def ask(body: Ask, uid: str = Depends(user)):
    return await _ask(body.question, uid, body.session_id)


@app.post("/v1/agui")
async def agui_run(request: Request, uid: str = Depends(user)):
    """AG-UI endpoint: body is a RunAgentInput, response is a server-sent event stream."""
    raw = await request.body()
    if len(raw) > 64 * 1024:
        raise HTTPException(413, "Request too large")
    try:
        body = json.loads(raw)
        assert isinstance(body, dict)
    except (ValueError, AssertionError):
        raise HTTPException(400, "Expected a JSON object")
    return StreamingResponse(agui.stream(body, store, run_agent, uid), media_type="text/event-stream",
                             headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@app.get("/v1/explain")
def explain_tech():
    return {"tech": explain.TECH}


async def _read(upload: UploadFile, limit: int) -> bytes:
    data = await upload.read(limit + 1)
    if len(data) > limit:
        raise HTTPException(413, "File too large")
    return data


@app.post("/v1/transcribe")
async def transcribe(audio: UploadFile = File(...), uid: str = Depends(user)):
    """Speech to text only; the UI then asks through /v1/agui."""
    data = await _read(audio, 8 * 1024 * 1024)
    try:
        text = await asyncio.to_thread(voice.transcribe, data, audio.content_type)
    except ValueError as error:
        raise HTTPException(415, str(error))
    if not text:
        raise HTTPException(422, "No speech detected")
    return {"transcript": text[:500]}


@app.post("/v1/voice")
async def voice_question(audio: UploadFile = File(...), uid: str = Depends(user)):
    data = await _read(audio, 8 * 1024 * 1024)
    try:
        text = await asyncio.to_thread(voice.transcribe, data, audio.content_type)
    except ValueError as error:
        raise HTTPException(415, str(error))
    if not text:
        raise HTTPException(422, "No speech detected")
    return {"transcript": text, **await _ask(text[:500], uid)}


@app.post("/v1/verify-photo")
async def verify_photo(photo: UploadFile = File(...), uid: str = Depends(user)):
    data = await _read(photo, verify.MAX_BYTES)
    try:
        return await asyncio.to_thread(verify.check_image, data, photo.content_type)
    except ValueError as error:
        raise HTTPException(415, str(error))


@app.websocket("/v1/live")
async def live(ws: WebSocket):
    """First message: {"token": "...", "translate_to": "hi" | null}. Then binary PCM."""
    if os.getenv("MV_LOCAL_ONLY") == "1":
        return await ws.close(code=4403)
    await ws.accept()
    try:
        hello = json.loads(await asyncio.wait_for(ws.receive_text(), 10))
        token = hello.get("token")
        uid = await asyncio.to_thread(authenticate, f"Bearer {token}" if token else None,
                                      ws.client.host if ws.client else "")
        await asyncio.to_thread(check_app, hello.get("appCheck"))
        ws.state.trace_uid = uid
        trace.mark("model", "Live voice")
        try:
            await asyncio.to_thread(merchant.entitled, uid)
        except HTTPException:
            return await ws.close(code=4403)
        if not await take(store, f"live:{uid}", 3):
            return await ws.close(code=4429)

        async def receive_audio():
            while True:
                chunk = await ws.receive_bytes()
                if len(chunk) <= 64_000:
                    yield chunk

        async with asyncio.timeout(LIVE_SECONDS):
            await voice.bridge(receive_audio, ws.send_bytes,
                               lambda t: ws.send_json({"transcript": t}), hello.get("translate_to"))
    except AuthError:
        await ws.close(code=4401)
    except Exception as error:  # disconnects, timeouts, upstream errors
        log.info("live session ended: %s", type(error).__name__)
        try:
            await ws.close()
        except RuntimeError:
            pass


# Mounted last so the API routes above take priority.
app.mount("/", StaticFiles(directory=STATIC, html=True), name="web")
