"""Tenant-bound planning. Approval activates a tracked internal target only."""
import asyncio
from datetime import date
import os
import uuid

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from geo_agent import commerce, trace, customer
from geo_agent.scenarios import Scenario, calculate, facts
from . import merchant


class Outcome(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")
    actual: int = Field(ge=-10**14, le=10**14)


def reserve(uid, limit):
    from google.cloud import firestore
    client = merchant.firestore()
    doc = client.collection("merchants").document(merchant.tenant(uid)).collection("records").document("usage")
    today = date.today().isoformat()

    @firestore.transactional
    def increment(transaction):
        row = doc.get(transaction=transaction).to_dict() or {}
        count = row.get("used", 0) if row.get("date") == today else 0
        if count < limit:
            transaction.set(doc, {"date": today, "used": count + 1})
        return count + 1
    return increment(client.transaction())


def context(uid):
    """Only aggregate workspace facts, scoped to the current identity."""
    profile = merchant.record(uid, "profile")
    target = merchant.record(uid, "target")
    history = merchant.history(uid)
    report = {}
    if target:
        scenario = Scenario(question="Approved target", **target["assumptions"])
        report = {k: f"Approved {target['day']}. {v}" for k, v in
                  facts(scenario, target["stats"], profile, history).items()}
        if "error" in target:
            report["evaluation"] = f"Actual minus target {target['error']/100:,.2f}."
    if history:
        last = history[0]
        report["marketing"] = f"On {last['day']} you recorded {last['views']} views and {last['calls']} calls."
        report["customer"] = f"{len(history)} daily entries. Most recent visit count {last['visits']}."
    if profile:
        report["storefront"] = "Check these missing fields: " + (", ".join(merchant.audit(profile)) or "none") + "."
    idea = customer.ideas(profile, history, target)[0]
    report["customer"] = " ".join([idea["basis"], idea["action"], idea["measure"]])
    trace.mark("source", f"Merchant profile, {len(history)} daily records, " +
               ("approved target" if target else "no target"))
    forecast = merchant.record(uid, "forecast")
    if forecast:
        report["demand"] = (f"{forecast['engine']} estimated {sum(forecast['values'])} units for the "
                            f"seven days after {forecast['day']}.")
    return report


def interval(body, stats):
    from geo_agent.research import monte_carlo, jax
    values = monte_carlo(jax.random.key(0), float(body.expected), float(body.volatility),
                         float(stats["margin"]), float(stats["units"]), float(body.fixed))
    return [round(float(x)) for x in values]


async def consume_plan(uid, store):
    key = f"plans:{merchant.tenant(uid)}:{date.today()}"
    limit = int(os.getenv("MV_DAILY_PLANS", "30"))
    if os.getenv("K_SERVICE") or os.getenv("MERCHANT_DATABASE"):
        count = await asyncio.to_thread(reserve, uid, limit)
    else:
        count = await store.incr(key, 90000)
    if count > limit:
        raise HTTPException(429, "Daily planning quota reached.")
    return limit, count


def routes(identity, store):
    router = APIRouter(prefix="/v1/twin")

    @router.get("")
    def state(uid=Depends(identity)):
        return {"roles": commerce.ROLES, "active": merchant.record(uid, "target"),
                "forecast": merchant.record(uid, "forecast"),
                "daily_limit": int(os.getenv("MV_DAILY_PLANS", "30"))}

    @router.post("/plan")
    async def plan(body: Scenario, uid=Depends(identity)):
        if body.focus and body.focus not in commerce.ROLES:
            raise HTTPException(422, "Unknown specialist")
        limit, count = await consume_plan(uid, store)
        trace.mark("source", "Merchant scenario and spending limit")
        stats = await asyncio.to_thread(calculate, body)
        trace.mark("tool", stats["engine"], tech=[31] if stats["engine"].startswith("OR-Tools") else [])
        if body.volatility is not None:
            try:
                trace.mark("tool", "JAX uncertainty simulation")
                stats["interval"] = await asyncio.to_thread(interval, body, stats)
                trace.mark("result", "JAX interval", tech=[23,27])
            except ImportError:
                raise HTTPException(503, "Install the local JAX dependencies or clear demand deviation.") from None
        profile = await asyncio.to_thread(merchant.record, uid, "profile")
        days = await asyncio.to_thread(merchant.history, uid)
        inputs = facts(body, stats, profile, days)
        last = await asyncio.to_thread(merchant.record, uid, "target")
        if "error" in last:
            variance = last["error"]/100
            inputs["evaluation"] = f"Previous actual minus target {variance:,.2f}."
            inputs["ceo"] += f" Last target variance {variance:,.2f}."
        report = await commerce.consult(body.question, inputs, body.focus)
        complex_task = len(report["agents"]) == 3 or len(body.question.split()) > 24
        model, summary = await commerce.narrate(report, complex_task)
        proposal = {"id": uuid.uuid4().hex, "day": date.today().isoformat(),
                    "assumptions": body.model_dump(exclude={"question"}), "stats": stats}
        trace.relate(proposal["id"])
        await asyncio.to_thread(merchant.record, uid, "draft", proposal)
        trace.mark("result", "Draft saved for approval")
        return {**report, **proposal, "model": model, "summary": summary, "remaining": limit-count}

    @router.post("/approve/{proposal}")
    def approve(proposal: uuid.UUID, uid=Depends(identity)):
        trace.relate(proposal.hex)
        draft = merchant.record(uid, "draft")
        if draft.get("id") != proposal.hex:
            raise HTTPException(409, "Refresh the proposal before approving.")
        current = merchant.record(uid, "target")
        if current.get("id") == proposal.hex:
            return current
        trace.mark("action", "Activate internal target")
        return merchant.record(uid, "target", draft)

    @router.post("/outcome/{proposal}")
    def outcome(proposal: uuid.UUID, body: Outcome, uid=Depends(identity)):
        trace.relate(proposal.hex)
        current = merchant.record(uid, "target")
        if current.get("id") != proposal.hex:
            raise HTTPException(409, "Target changed. Refresh first.")
        trace.mark("action", "Compare actual profit with target")
        current.update(actual=body.actual, error=body.actual-current["stats"]["profit"])
        merchant.record(uid, "result-"+proposal.hex, current)
        return merchant.record(uid, "target", current)

    return router
