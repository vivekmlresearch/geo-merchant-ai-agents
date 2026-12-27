"""screen -> cache -> fast path -> full ADK agent -> grounding check."""
import asyncio
import os
import time

from ..config import settings
from .. import trace
from ..tools import isochrones, network
from . import armor, decisions, fastpath, limiter, live_places
from .protect import with_retry

CACHE_TTL = int(os.getenv("CACHE_TTL_SECONDS", "300"))


UPSTREAM_PER_MINUTE = int(os.getenv("ISOCHRONES_PER_MINUTE", "300"))
AGENT_COST = 4  # extra tokens for a question that needs the AI agents


class RateLimited(Exception):
    def __init__(self, retry_after: int):
        super().__init__(f"Too many requests. Try again in {retry_after} seconds.")
        self.retry_after = retry_after


class Blocked(Exception):
    pass


async def route_text(text: str) -> dict:
    if os.getenv("USE_DECISIONS", "0") == "1":
        try:
            answers = await with_retry(lambda: asyncio.to_thread(
                decisions.decide, text, decisions.routing_questions()))
            return decisions.parse_route(answers)
        except Exception:
            pass  # degrade to the offline router
    return decisions.keyword_route(text)


async def _charge(store, key: str, per_minute: int, cost: int = 1, burst: int = None) -> None:
    decision = await limiter.take(store, key, per_minute, cost, burst)
    if not decision:
        raise RateLimited(decision.retry_after)


async def answer(text: str, store, agent, user: str, session_id: str = None,
                 on_step=lambda step: None) -> dict:
    """`agent` is an async callable (text, user, session_id) -> {answer, layers, evidence, session_id}."""
    on_step("understand")
    if os.getenv("MV_LOCAL_ONLY") == "1" or (not settings().demo and text.lower().startswith("business:")):
        from ..commerce import consult
        on_step("agent")
        from server.twin import context
        facts = await asyncio.to_thread(context, user)
        report = await consult(text, facts)
        from ..commerce import narrate
        model, summary = await narrate(report, len(report["agents"]) == 3)
        return {"path": "agent", "layers": {}, "answer": f"{model} guidance. No live lookup.\n" +
                "\n".join(report["notes"] + [summary]), "agents": report["agents"]}
    if armor.template() and await asyncio.to_thread(armor.screen, text):
        raise Blocked("This request cannot be processed.")
    direct = live_places.parse(text) if not settings().demo else None
    route = await route_text(text)
    if route["attack"] >= 0.5:
        raise Blocked("This request cannot be processed.")

    async def lookup(query):
        await _charge(store, "upstream:places", int(os.getenv("PLACES_PER_MINUTE", "120")), burst=10)
        on_step("query")
        trace.mark("tool", "Places text search")
        result = await live_places.search(query)
        if result.get("unavailable"):
            trace.fail("Google Places unavailable")
        return result

    if direct:
        return await lookup(direct)
    # Follow-ups (session_id) need conversation history, so they skip the fast path.
    # Reachability wording is parsed exactly; a model is not asked to read numbers.
    reach = isochrones.parse_question(text)
    planned = network.parse_question(text) or (
        ("reach", reach) if reach else None if session_id else fastpath.plan(route))
    if planned and planned[0] == "dispatch" and not settings().demo:
        raise Blocked("Delivery planning requires real customer stops. Sample stops are disabled.")
    if planned:
        trace.mark("tool", "Direct lookup / " + planned[0])
        # Live Google Maps isochrones may not be cached or stored.
        cacheable = settings().demo
        if cacheable:
            key = fastpath.cache_key(*planned)
            on_step("cache")
            hit = await store.get(key)
            if hit:
                return {**hit, "path": "cache"}
        elif planned[0] == "dispatch":
            await _charge(store, "upstream:routes", 60, burst=10)
        else:
            # Small burst plus 90% refill stays within the per-minute API quota.
            await _charge(store, "upstream:isochrones", int(UPSTREAM_PER_MINUTE * 0.9),
                          cost=network.calls(*planned), burst=max(1, UPSTREAM_PER_MINUTE // 10))
        on_step("query")
        result = await asyncio.to_thread(fastpath.run, *planned)
        if cacheable:
            await store.set(key, result, CACHE_TTL)
        return result
    await _charge(store, f"user:{user}", int(os.getenv("REQUESTS_PER_MINUTE", "20")), AGENT_COST)
    daily = int(os.getenv("TOKENS_PER_USER_PER_DAY", "0"))  # 0 = no limit
    budget = f"tokens:{user}:{int(time.time() // 86400)}"
    if daily and int(await store.get(budget) or 0) >= daily:
        raise RateLimited(86400 - int(time.time() % 86400))
    on_step("agent")
    result = await agent(text, user, session_id)
    if daily:
        used = sum((result.get("usage") or {}).values())
        await store.incr(budget, 90000, used)
    evidence = result.pop("evidence", None)
    if not settings().demo:
        for item in reversed(evidence or []):
            request = item.get("search_local_businesses") if isinstance(item, dict) else None
            if isinstance(request, dict) and request.get("status") == "requested":
                result.update(await lookup(request["query"]))
                return result
    from ..commerce import sampled
    import uuid
    if evidence and os.getenv("USE_DECISIONS", "0") == "1" and sampled(uuid.uuid4().hex):
        on_step("verify")
        try:
            score = await asyncio.to_thread(decisions.grounded, result["answer"], evidence)
            result["grounding_score"] = round(score, 2)
            if score < 0.5:
                result["warning"] = "Some statements could not be verified against the data."
        except Exception:
            result["warning"] = "Grounding check unavailable."
    return {**result, "path": "agent"}
