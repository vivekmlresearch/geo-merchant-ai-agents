"""Read-only full-team review. One immutable tenant snapshot per invocation."""
import asyncio
import json
import time
from datetime import date
from typing import Callable

from google.adk.agents import BaseAgent
from google.adk.events import Event
from google.adk.runners import InMemoryRunner
from google.genai import types

from geo_agent import commerce, customer, trace
from geo_agent.scenarios import Scenario, calculate
from geo_agent.tracking import tracked
from . import merchant


# Upstream specialists run before the synthesis and validation stages.
ORDER = ("governance storefront location digital-commerce demand inventory logistics supply-chain "
         "competitor pricing negotiation cfo simulation risk optimization customer marketing research evaluation ceo").split()
LINKS = {
    "profile": "/merchant.html#listing", "sales": "/merchant.html#performance",
    "scenario": "/twin.html", "catalog": "/merchant.html#catalog",
    "feedback": "/merchant.html#reviews", "places": "/cities.html",
    "target": "/twin.html#target", "activity": "/activity.html"
}


def snapshot(uid):
    return dict(portfolio=merchant.record(uid, "portfolio"), profile=merchant.record(uid, "profile"), days=merchant.history(uid),
                catalog=merchant.record(uid, "catalog-summary"),
                draft=merchant.record(uid, "draft"), target=merchant.record(uid, "target"),
                forecast=merchant.record(uid, "forecast"))


def money(n):
    return f"{n / 100:,.2f}"


def analyze(key, data, prior):
    profile, days, target = data["profile"], data["days"], data["target"]
    plan = data["draft"] or target
    missing = merchant.audit(profile)

    def result(source, finding, task, link, needs=False, tech=()):
        return dict(source=source, finding=finding, action=task, link=LINKS[link],
                    status="needs_input" if needs else "completed", tech=list(tech))

    portfolio = data.get("portfolio", {})
    sites = list(portfolio.get("sites", {}).values())
    ads = list(portfolio.get("ads", {}).values())
    revision = f"Merchant portfolio / revision {portfolio.get('version', 0)}"
    if sites and key in ("inventory", "location"):
        if key == "inventory":
            mismatch = sum(s["stock"] != s["online"] for s in sites)
            low = sum(s["stock"] <= s["threshold"] for s in sites)
            finding = f"{mismatch} stock mismatches. {low} at or below reorder level across {len(sites)} tracked items."
            action = "Review flagged locations before changing quantities." if low or mismatch else "Verify stock again after the next delivery."
        else:
            missing_hours = sum(not s["hours"] for s in sites)
            finding = f"{len(sites)} locations in {len(set(s['region'] for s in sites))} regions. {missing_hours} missing opening hours."
            action = "Update hours before comparing local traffic." if missing_hours else "Check service areas against actual delivery coverage."
        return {**result(revision, finding, action, "profile"), "link": "/"}
    if ads and key == "marketing":
        weak = sum(a["spend"] > a["revenue"] for a in ads)
        return {**result(revision, f"{weak} of {len(ads)} daily ad records have revenue below spend.",
                         "Check attribution and gross margin before changing budgets.", "sales"), "link": "/campaigns.html"}
    if key == "governance":
        return result("Execution policy", "Read-only review. No publication, payment or customer outreach.",
                      "Inspect the access scope and tools in this run.", "activity")
    if key == "storefront":
        return result("Workspace listing", "Missing fields: " + ", ".join(missing) if missing else "All six workspace fields supplied.",
                      "Verify public contact details and opening hours.", "profile", bool(missing))
    if key == "location":
        return result("Listing and daily metrics", "Service area supplied." if profile.get("area") else "No service area recorded.",
                      "Check trade-area coverage and travel access." if profile.get("area") else "Enter the neighborhood, city and country.",
                      "places" if profile.get("area") else "profile", not profile.get("area"))
    if key == "digital-commerce":
        if counts := data.get("catalog"):
            return result("Saved audit counts / "+counts["saved"],
                          f"{counts['checked']} products reviewed. Missing titles {counts['title']}, "
                          f"price checks {counts['price']}, missing availability {counts['availability']}, "
                          f"reported issues {counts['issues']}.",
                          "Resolve price and availability flags first. Repeat the audit after changes.", "catalog")
        return result("Listing and catalog availability", ("Website supplied." if profile.get("website") else "Website missing.") +
                      " Product files stay in your browser.", "Run the local catalog audit to identify missing prices and stock.", "catalog", True)
    if key == "demand":
        from geo_agent.batch import forecast
        f = data["forecast"]
        if not f or (days and days[0]["day"] > f["day"]):
            f = forecast(days, baseline=True) or f
        if f:
            age = (date.today()-date.fromisoformat(f["day"])).days
            return result("Sales forecast", f"{f['engine']} projected {sum(f['values'])} units for seven days after {f['day']}.",
                          "Refresh outdated sales records." if age >= 7 else "Check against actual unit sales.", "sales", age >= 7)
        values = [d["units"] for d in days if d.get("units") is not None]
        return result("Unit sales", f"{sum(values)} units over {len(values)} reported days. No batch forecast.",
                      "Record 14 consecutive days of units for the next batch.", "sales", True)
    if key == "customer":
        idea = customer.ideas(profile, days, target)[0]
        return {**result("Listing, visits and target", idea["basis"], idea["action"]+" "+idea["measure"], "feedback"), "link":idea["link"]}
    if key == "marketing":
        if not days or not days[0]["views"]:
            return result("Daily performance", "No recent nonzero view count.", "Record views and calls for the same day.", "sales", True)
        d = days[0]
        return result("Daily performance", f"{100*d['calls']/d['views']:.1f} calls per 100 views on {d['day']}.",
                      "Test one listing change and compare matching weekdays.", "sales")
    if key == "research":
        return result("Recorded observations", f"{len(days)} daily records available for comparison.",
                      "Compare visits before and after a single storefront change over matched weeks.", "sales", len(days)<14)
    if key == "evaluation":
        if "error" not in target:
            return result("Approved target", "No measured outcome for an approved plan.", "Record actual profit to assess the target.", "target", True)
        return result("Approved outcome", f"Actual minus target profit: {money(target['error'])}.", "Review missed assumptions before approving another plan.", "target")
    if key == "ceo":
        gaps = [r for r in prior if r["status"] != "completed"]
        priority = next((r for r in gaps if r["key"] in ("storefront","inventory","demand","risk")), None)
        priority = priority or (gaps[0] if gaps else next((r for r in prior if r["key"]=="customer"), prior[0] if prior else None))
        if not priority:
            return result("Specialist handoffs", "No specialists active.", "Start a specialist before synthesis.", "activity", True)
        return {**result("Specialist handoffs", f"{len(prior)} checks reviewed. {len(gaps)} need attention.",
                         priority["agent"]+" priority: "+priority["action"], "scenario"), "link":priority["link"]}

    if not plan:
        needs = {"competitor":"a comparable rival price", "pricing":"unit price and cost",
                 "inventory":"available stock and expected demand", "logistics":"planned volume and capacity",
                 "supply-chain":"a unit cost and spending limit", "negotiation":"a landed cost and proposed price",
                 "cfo":"a baseline and proposed operating plan", "simulation":"a proposed price and volume",
                 "risk":"downside assumptions", "optimization":"stock, demand and budget constraints"}
        return result("Scenario availability", "Missing "+needs[key]+".", "Run a comparison in the decision lab.", "scenario", True)

    source = ("Latest scenario" if data["draft"] else "Approved plan") + " / " + plan["day"]
    s = Scenario(question="Business review", **plan["assumptions"])
    r = plan["stats"]
    if key == "competitor":
        if s.rival is None:
            return result(source, "No competitor quote recorded.", "Enter a comparable price in the decision lab.", "scenario", True)
        return result(source, f"Proposed price minus competitor price: {money(s.proposed-s.rival)}.", "Check pack size and quote date.", "scenario")
    if key == "optimization":
        fresh = calculate(s)
        tech = [31] if fresh["engine"].startswith("OR-Tools") else []
        return result(source, f"{fresh['engine']} selected {fresh['units']} units within stock and budget.",
                      "Verify maximum volume against fulfillment capacity.", "scenario", tech=tech)
    if key == "risk" and s.volatility is not None:
        from .twin import interval
        try:
            low, mid, high = interval(s, r)
            return result(source, f"Profit P10 / P50 / P90: {money(low)} / {money(mid)} / {money(high)}.",
                          "Test whether the lower outcome is affordable.", "scenario", tech=[23,27])
        except ImportError:
            return result(source, "JAX unavailable. Deterministic downside: "+money(r["downside"])+".",
                          "Install local CPU dependencies for the interval.", "scenario", True)
    if key == "simulation":
        scenarios = [min(r["units"], s.expected*pct//100)*r["margin"]-s.fixed for pct in (70,85,100)]
        return result(source, "Profit at 70%, 85% and 100% of expected demand: "+", ".join(map(money,scenarios))+".",
                      "Try a second price at the same demand.", "scenario", tech=[39])
    checks = {
        "inventory": (f"{max(0,s.expected-s.stock)} units short before budget constraints.", "Verify stock before promising availability."),
        "logistics": (f"{r['trips']} minimum trips at {s.capacity} units per trip.", "Confirm delivery windows and real stop addresses."),
        "supply-chain": (f"Unused variable budget: {money(s.budget-r['cost'])}.", "Compare supplier minimums with the available budget."),
        "pricing": (f"Contribution per unit: {money(s.proposed-s.cost)}.", "Check break-even volume before discounting."),
        "negotiation": ("Break-even unit cost at planned volume: "+money(s.proposed-(s.fixed+r["units"]-1)//r["units"])+"."
                        if r["units"] else "No viable order volume at current constraints.", "Request a landed-cost quote before committing."),
        "cfo": (f"Modeled profit {money(r['profit'])}, change {money(r['delta'])}.", "Reconcile fixed expenses with the same period."),
        "risk": (f"Profit after a 20% demand drop: {money(r['downside'])}.", "Review cash exposure if the downside occurs.")
    }
    return result(source, *checks[key], "scenario")


class ReviewAgent(BaseAgent):
    task: Callable
    role: str

    async def _run_async_impl(self, ctx):
        start = time.perf_counter()
        try:
            rule = await asyncio.to_thread(commerce.guidance, self.role)
            row = await asyncio.to_thread(self.task)
            row["check"] = rule
            row["version"] = commerce.skill_revision(self.role)
        except Exception as exc:
            row = dict(status="failed", finding=type(exc).__name__, action="Check the inputs and retry.",
                       source="Agent execution", link="/activity.html", tech=[])
        row.update(key=self.role, agent=self.description, skill="mv-"+self.role,
                   duration=round(1000*(time.perf_counter()-start), 2))
        yield Event(author=self.name, content=types.Content(role="model", parts=[types.Part(text=json.dumps(row))]))


class ReviewTeam(commerce.DecisionTeam):
    async def _run_async_impl(self, ctx):
        async def collect(agent):
            key = agent.name.removesuffix("_agent").replace("_", "-")
            trace.mark("agent", agent.description, skill="mv-"+key, tech=[1,2,3])
            return [event async for event in agent.run_async(ctx)]

        peers = [a for a in self.sub_agents if a.role != "ceo"]
        tasks = [asyncio.create_task(collect(a)) for a in peers]
        try:
            for ready in asyncio.as_completed(tasks):
                for event in await ready:
                    yield event
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
        for agent in self.sub_agents:
            if agent.role == "ceo":
                for event in await collect(agent):
                    yield event


async def execute(uid, data=None, roles=None):
    if data is None:
        data = await asyncio.to_thread(snapshot, uid)
    roles = ORDER if roles is None else roles
    rows = []
    if plan := data["draft"] or data["target"]:
        trace.relate(plan["id"])
    trace.mark("source", f"{uid and 'Saved workspace' or 'Simulation'} / {len(data['days'])} daily entries")
    trace.mark("route", f"Parallel review / read-only / {len(roles)} specialists", tech=[1,2])
    team = ReviewTeam(name="merchantverse", sub_agents=[
        ReviewAgent(name=k.replace("-", "_")+"_agent", role=k, description=commerce.ROLES[k]["name"],
                    task=lambda role=k: analyze(role, data, rows)) for k in roles])
    runner = InMemoryRunner(app=tracked(team.name, team))
    run = trace.current.get()
    run["reviews"] = rows
    try:
        session = await runner.session_service.create_session(app_name=runner.app_name, user_id="review")
        message = types.Content(role="user", parts=[types.Part(text="Review saved merchant evidence")])
        async for event in runner.run_async(user_id="review", session_id=session.id, new_message=message):
            if event.content and event.content.parts and event.author != "user":
                row = json.loads(event.content.parts[0].text)
                rows.append(row)
                rows.sort(key=lambda result: roles.index(result["key"]))
                trace.mark("result", row["agent"]+" / "+row["status"], elapsed=row["duration"],
                           tech=([3] if "check" in row else [])+row["tech"])
                yield row
        valid = [r["key"] for r in rows] == roles
        trace.mark("evaluation", "Specialist coverage and result validation", tech=[34,42])
        if not valid or any(r["status"]=="failed" or not r["action"] for r in rows):
            trace.fail("Incomplete specialist review")
    finally:
        await runner.close()
