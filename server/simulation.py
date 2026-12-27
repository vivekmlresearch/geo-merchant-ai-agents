"""Bounded, loopback-only exercise of the review pipeline. No tenant storage."""
import asyncio
import logging
import os
from collections import deque
from datetime import date, datetime, timedelta
from random import Random

from fastapi import HTTPException, Query, Request
from geo_agent import trace
from geo_agent.scenarios import Scenario, calculate
from geo_agent.batch import forecast
from . import review

STORES = [("Orchard", "Grocer", "Weekend rush", 45, 100),
          ("Rye", "Bakery", "Stock shortage", 24, 6),
          ("Petal", "Florist", "Discount test", 32, 20)]


def scenario(index, cycle):
    name, category, test, volume, stock = STORES[index]
    rng = Random(f"{index}/{cycle}")
    today = date.today()
    customers = [dict(id=f"{name}-{cycle}-{i}", intent=rng.choice(["browse","call","visit","order"]))
                 for i in range(volume + rng.randrange(15))]
    def count(*actions):
        return sum(c["intent"] in actions for c in customers)
    units = min(stock, count("order"))
    days = [dict(day=str(today), views=len(customers), calls=count("call"),
                 visits=count("visit","order"), units=units)]
    for i in range(1, 15):
        days.append(dict(day=str(today-timedelta(days=i)), views=volume, calls=rng.randrange(6),
                         visits=18, units=rng.randint(3, min(stock,18))))
    s = Scenario(question=test, price=500, cost=220, fixed=900, demand=days[1]["units"],
                 stock=stock, budget=4800, proposed=425 if index==2 else 515,
                 expected=count("order","visit"), capacity=8, rival=490)
    stats = calculate(s)
    actual = units*(s.proposed-s.cost)-s.fixed
    target = dict(id=f"{name}-{cycle}", day=str(today), stats=stats, actual=actual,
                  error=actual-stats["profit"], assumptions=s.model_dump(exclude={"question"}))
    return dict(profile=dict(name=name, category=category, area="Test district", phone="test",
                             website="https://example.invalid", hours="9-5"),
                days=days, draft={}, target=target, forecast=forecast(days, baseline=True),
                catalog=dict(saved=str(today), checked=stock, title=0, price=0,
                             availability=int(stock<count("order")), issues=0)), customers


def actions(run):
    """One log entry per specialist in a finished run, stamped with the time that agent stopped."""
    started = datetime.fromisoformat(run["started"])
    rows = {r["key"].replace("-", "_") + "_agent": r for r in run.get("reviews", [])}
    log = []
    for step in run.get("executions", []):
        if step["parent"] is None:  # the team coordinator, whose span covers the whole run
            continue
        row = rows.get(step["agent"], {})
        key = step["agent"].removesuffix("_agent").replace("_", "-")
        ended = started + timedelta(milliseconds=step["ms"] + (step["duration"] or 0))
        log.append(dict(id=run["id"] + "-" + key, run=run["id"], key=key, agent=row.get("agent", key),
                        at=ended.isoformat(timespec="milliseconds"), merchant=run["merchant"], scenario=run["scenario"],
                        activity=row.get("finding", "Stopped before returning a result."), next=row.get("action", ""),
                        source=row.get("source", ""), skill=row.get("skill", ""), version=row.get("version", ""),
                        status=row.get("status", "interrupted"), start=step["ms"], duration=step["duration"],
                        tokens=step["input"] + step["output"], tools=[t["name"] for t in step["tools"]]))
    return log


def enabled():
    return (os.getenv("MV_LOCAL_ONLY")=="1" and os.getenv("AUTH_MODE")=="none"
            and not os.getenv("K_SERVICE"))


class Lab:
    def __init__(self):
        self.active = set(review.ORDER)
        self.history = deque(maxlen=30)
        self.log = deque(maxlen=600)
        self.cycle = self.sessions = self.checks = self.errors = 0
        self.wake = asyncio.Event()
        self.busy = False

    async def run(self, index, roles):
        token = trace.begin("Simulation")
        try:
            data, customers = await asyncio.to_thread(scenario, index, self.cycle)
            async for _ in review.execute(None, data, roles):
                pass
            self.history.appendleft(dict(**trace.snapshot(), merchant=STORES[index][0],
                                         scenario=STORES[index][2], customers=customers,
                                         metrics=data["days"][0], assumptions=data["target"]["assumptions"]))
            self.sessions += len(customers)
            self.checks += len(trace.current.get()["reviews"])
        except Exception:
            self.errors += 1
            logging.exception("Simulation failed")
            self.history.appendleft(dict(**trace.snapshot(), merchant=STORES[index][0],
                                         scenario="Run interrupted", customers=[], metrics={}))
            self.history[0]["status"] = "failed"
        finally:
            self.log.extend(actions(self.history[0]))
            trace.current.reset(token)

    async def loop(self):
        while True:
            self.wake.clear()
            roles = [k for k in review.ORDER if k in self.active]
            if roles:
                self.cycle += 1
                self.busy = True
                try:
                    await asyncio.gather(*(self.run(i, roles) for i in range(len(STORES))))
                finally:
                    self.busy = False
            try:
                await asyncio.wait_for(self.wake.wait(), 15 if roles else None)
            except asyncio.TimeoutError:
                pass

    def recent(self, agent="", status="", limit=20):
        found = [a for a in self.log if agent in ("", a["key"]) and status in ("", a["status"])]
        return sorted(found, key=lambda a: a["at"], reverse=True)[:limit]

    def state(self):
        return dict(active=sorted(self.active), roles=review.ORDER, cycle=self.cycle,
                    busy=self.busy, sessions=self.sessions, checks=self.checks, errors=self.errors,
                    runs=[{k:r[k] for k in ("id","merchant","scenario","started","status","duration")}
                          for r in self.history], latest=list(self.history)[:3])


async def endpoint(request: Request, role: str="", action: str="", run: str="", agent: str="", status: str="",
                   limit: int=Query(20, ge=1, le=600)):
    if not enabled() or request.client.host!="127.0.0.1" or request.url.hostname not in ("localhost","127.0.0.1"):
        raise HTTPException(403,"Local scenarios require scripts/local.py")
    lab = request.app.state.lab
    if request.method=="POST":
        if request.headers.get("x-mv-control")!="local" or role not in ["all", *review.ORDER] or action not in ("start","stop"):
            raise HTTPException(400,"Invalid control")
        keys = set(review.ORDER if role=="all" else [role])
        if action=="start":
            if keys-lab.active:
                lab.active.update(keys)
                lab.wake.set()
        else:
            lab.active.difference_update(keys)
    if run:
        for item in lab.history:
            if item["id"]==run:
                return item
        raise HTTPException(404,"Run expired")
    return dict(**lab.state(), actions=lab.recent(agent, status, limit), scheduled=bool(request.app.state.schedule),
                scheduleStatus=request.app.state.schedule_status)
