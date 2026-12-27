"""Server-assigned traces across HTTP, streaming, A2A and scheduled work."""
import asyncio
import json
import logging
import os
from contextlib import asynccontextmanager

from geo_agent import trace
from . import merchant

log = logging.getLogger("merchant.traces")
OPERATIONS = {
    "/v1/portfolio": "Portfolio update",
    "/v1/merchant/catalog-summary": "Save catalog counts",
    "/v1/execute": "Full team review",
    "/v1/ask": "Business question", "/v1/agui": "Agent chat", "/v1/voice": "Voice question",
    "/v1/live": "Live audio", "/v1/transcribe": "Transcription", "/v1/verify-photo": "Photo check",
    "/v1/merchant/ideas": "Customer ideas", "/v1/merchant/recommend": "Recommendations",
    "/v1/merchant/reviews": "Review analysis", "/v1/merchant/compare": "Location comparison",
    "/v1/merchant/google": "Listing audit", "/v1/twin/plan": "Scenario comparison",
    "/v1/twin/approve": "Target approval", "/v1/twin/outcome": "Outcome recorded",
}


def recent(uid):
    if os.getenv("K_SERVICE") or os.getenv("MERCHANT_DATABASE"):
        docs = merchant.firestore().collection("merchants").document(merchant.tenant(uid)).collection("records")
        return [d.to_dict() for d in docs.order_by("started", direction="DESCENDING").limit(50).stream()]
    with merchant._db_lock, merchant.local_db() as db:
        rows = db.execute("SELECT v FROM records WHERE owner=? AND k LIKE 'trace-%' ORDER BY k DESC LIMIT 50",
                          (merchant.tenant(uid),))
        return [json.loads(row[0]) for row in rows]


async def persist(uid, run):
    key = "trace-" + run["started"] + "-" + run["id"]
    await asyncio.shield(asyncio.to_thread(merchant.record, uid, key, run))


@asynccontextmanager
async def capture(kind, state):
    token = trace.begin(kind)
    try:
        yield trace.current.get()
    except asyncio.CancelledError:
        trace.fail("Request cancelled")
        raise
    except Exception as exc:
        trace.fail(type(exc).__name__)
        raise
    finally:
        try:
            run = trace.snapshot()
            if state.get("trace_uid") and not state.get("trace_written"):
                await persist(state["trace_uid"], run)
        except Exception:
            log.exception("Could not persist trace %s", trace.current.get()["id"])
        finally:
            trace.current.reset(token)


class Middleware:
    def __init__(self, app, a2a=False):
        self.app, self.a2a = app, a2a

    async def __call__(self, scope, receive, send):
        if scope["type"] not in ("http", "websocket") or scope.get("method", "POST") != "POST":
            return await self.app(scope, receive, send)
        path = scope["path"].rstrip("/")
        kind = "Agent-to-agent" if self.a2a else OPERATIONS.get(path, OPERATIONS.get(path.rsplit("/",1)[0]))
        if not kind:
            return await self.app(scope, receive, send)
        async with capture(kind, scope.setdefault("state", {})) as run:
            if self.a2a:
                trace.mark("transport", "A2A request", tech=[8])
            async def output(event):
                if event["type"] == "http.response.start":
                    event.setdefault("headers", []).append((b"x-trace-id", run["id"].encode()))
                    run["http"] = event["status"]
                    if event["status"] >= 400:
                        trace.fail(f"HTTP {event['status']}")
                if event["type"] == "websocket.close" and event.get("code",1000) != 1000:
                    trace.fail("Audio connection closed")
                await send(event)
            await self.app(scope, receive, output)
