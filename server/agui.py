"""AG-UI event stream for one run. Framework-free so it works under FastAPI and the preview server."""
import asyncio
import json
import logging
import time
import uuid

from geo_agent import trace
from geo_agent.services import orchestrator

from . import a2ui, explain

log = logging.getLogger("geo")


def _record_span(step: str, start_ns: int) -> None:
    """One Cloud Trace span per step when telemetry is on; nothing when OpenTelemetry is absent."""
    try:
        from opentelemetry import trace
    except ImportError:
        return
    trace.get_tracer("geo").start_span(f"geo.{step}", start_time=start_ns).end()


def question_from(body: dict) -> str:
    for message in reversed(body.get("messages") or []):
        if isinstance(message, dict) and message.get("role") == "user":
            content = message.get("content")
            if isinstance(content, list):
                content = " ".join(p.get("text", "") for p in content if isinstance(p, dict))
            return (content or "").strip() if isinstance(content, str) else ""
    return ""


def sse(event: dict) -> str:
    return f"data: {json.dumps(event, default=str)}\n\n"


async def events(body: dict, store, agent, user: str):
    """Yield AG-UI events (dicts) for a RunAgentInput-shaped request body."""
    thread = str(body.get("threadId") or uuid.uuid4().hex)[:128]
    run = str(body.get("runId") or uuid.uuid4().hex)[:128]
    yield {"type": "RUN_STARTED", "threadId": thread, "runId": run}
    question = question_from(body)
    if not 3 <= len(question) <= 500:
        yield {"type": "RUN_ERROR", "message": "Ask a question of 3 to 500 characters.", "code": "bad_request"}
        return
    session = (body.get("forwardedProps") or {}).get("sessionId")
    queue = asyncio.Queue()
    work = asyncio.ensure_future(orchestrator.answer(
        question, store, agent, user, str(session)[:128] if session else None, on_step=queue.put_nowait))
    work.add_done_callback(lambda _: queue.put_nowait(None))
    steps, current, started = [], None, 0.0
    try:
        while True:
            step = await queue.get()
            if current:
                title, why, tech = explain.STEPS[current]
                steps.append({"title": title, "why": why, "tech": tech,
                              "ms": round((time.perf_counter() - started) * 1000)})
                _record_span(current, time.time_ns() - int((time.perf_counter() - started) * 1e9))
                yield {"type": "STEP_FINISHED", "stepName": title}
            if step is None:
                break
            current, started = step, time.perf_counter()
            yield {"type": "STEP_STARTED", "stepName": explain.STEPS[step][0]}
        result = work.result()
    except orchestrator.RateLimited as error:
        yield {"type": "RUN_ERROR", "message": str(error), "code": "rate_limited"}
        return
    except orchestrator.Blocked as error:
        yield {"type": "RUN_ERROR", "message": str(error), "code": "blocked"}
        return
    except Exception:
        ref = uuid.uuid4().hex[:8]
        log.exception("run failed ref=%s", ref)
        yield {"type": "RUN_ERROR", "message": f"Something went wrong (ref {ref}).", "code": "internal"}
        return
    finally:
        if not work.done():  # client went away
            work.cancel()
    if result.get("session_id"):
        yield {"type": "CUSTOM", "name": "geo.session", "value": {"sessionId": result["session_id"]}}
    if result.get("usage"):
        yield {"type": "CUSTOM", "name": "geo.usage", "value": result["usage"]}
    message = f"msg-{run}"
    yield {"type": "TEXT_MESSAGE_START", "messageId": message, "role": "assistant"}
    if result.get("answer"):
        yield {"type": "TEXT_MESSAGE_CONTENT", "messageId": message, "delta": result["answer"]}
    yield {"type": "TEXT_MESSAGE_END", "messageId": message}
    yield {"type": "ACTIVITY_SNAPSHOT", "messageId": f"a2ui-surface-{run}", "activityType": "a2ui-surface",
           "content": {"a2ui_operations": a2ui.surface(f"answer-{run}", result, steps)}}
    yield {"type": "RUN_FINISHED", "threadId": thread, "runId": run}


async def stream(body: dict, store, agent, user: str):
    async for event in events(body, store, agent, user):
        if event.get("type") == "RUN_ERROR":
            trace.fail(event.get("code", "stream error"))
        yield sse(event)
