import asyncio
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient

from geo_agent import batch, commerce
from geo_agent.scenarios import Scenario, calculate
from server import merchant
from server.app import app, identity

DATA = dict(question="price and stock", price=200, proposed=250, cost=100, fixed=100,
            stock=10, demand=8, expected=11, budget=900, capacity=5)


def test_20_skills_and_cache():
    for key, r in commerce.ROLES.items():
        assert key in commerce.select(key)
        assert 2 <= len(commerce.select(key)) <= 3
        assert commerce.guidance(key) and r["partner"] in commerce.ROLES
    assert len(commerce.ROLES) == 20
    assert commerce.select("profit") == commerce.select("earnings")
    assert commerce.public_advice(commerce.select("profit")) is commerce.public_advice(commerce.select("earnings"))
    report = asyncio.run(commerce.consult("stock price risk logistics"))
    assert len(report["agents"]) == len(report["notes"]) == 3


def test_model_route(monkeypatch):
    monkeypatch.setenv("MV_LOCAL_ONLY", "1")
    monkeypatch.setenv("MV_ALLOW_GEMINI", "1")
    monkeypatch.setenv("MV_GEMINI_KEY", "test")
    monkeypatch.delenv("MV_GEMMA_MODEL", raising=False)
    assert asyncio.run(commerce.narrate({"notes": []}, True))[0] == "Rules"
    monkeypatch.setenv("EVAL_SAMPLE_PERCENT", "0")
    assert not commerce.sampled("example")
    monkeypatch.setenv("EVAL_SAMPLE_PERCENT", "100")
    assert commerce.sampled("example")


def test_decision_lifecycle(tmp_path, monkeypatch):
    monkeypatch.setenv("MV_LOCAL_ONLY", "1")
    monkeypatch.setenv("MERCHANT_DB_PATH", str(tmp_path/"check.db"))
    monkeypatch.delenv("MERCHANT_DATABASE", raising=False)
    monkeypatch.setenv("MV_DAILY_PLANS", "1")
    monkeypatch.delenv("MV_GEMMA_MODEL", raising=False)
    try:
        with TestClient(app) as c:
            app.dependency_overrides[identity] = lambda: "planner-a"
            assert c.get("/config").json()["maps_key"] == ""
            assert c.post("/v1/merchant/compare", json={}).status_code == 503
            assert c.post("/v1/twin/plan", json=DATA | {"uid": "someone"}).status_code == 422
            d = c.post("/v1/twin/plan", json=DATA).json()
            assert d["stats"]["profit"] == 1250
            assert c.post("/v1/twin/plan", json=DATA).status_code == 429
            url = "/v1/twin/approve/"+d["id"]
            app.dependency_overrides[identity] = lambda: "planner-b"
            assert c.post(url).status_code == 409
            app.dependency_overrides[identity] = lambda: "planner-a"
            assert c.post(url).json()["id"] == d["id"]
            assert c.post(url.replace("approve", "outcome"), json={"actual": 1100}).json()["error"] == -150
            assert c.post(url).json()["error"] == -150
            reply = c.post("/v1/ask", json={"question": "Compare inventory and pricing"}).json()
            assert reply["agents"] and "Approved" in reply["answer"]
            app.dependency_overrides[identity] = lambda: "planner-b"
            other = c.post("/v1/ask", json={"question": "Compare inventory and pricing"}).json()
            assert "Approved" not in other["answer"]
    finally:
        app.dependency_overrides.clear()
        merchant.local_db().close()
        merchant._local_db.cache_clear()


def test_batch_gap(monkeypatch):
    monkeypatch.delenv("MV_TIMESFM_DIR", raising=False)
    series = [{"day": (date.today()-timedelta(days=i)).isoformat(), "units": i%7} for i in range(14)]
    assert batch.forecast(series)["values"] == [6,5,4,3,2,1,0]
    assert not batch.forecast(series[:6]+series[7:])
    assert not batch.forecast([{"day": d["day"], "visits": 123} for d in series])


@pytest.mark.parametrize("changes, units", [({},9), ({"proposed":80},0), ({"stock":0},0), ({"cost":0},10)])
def test_solver(changes, units):
    s = Scenario(**(DATA | changes))
    r = calculate(s)
    assert r["units"] == units and r["cost"] <= s.budget
    assert r["delta"] == r["profit"] - r["baseline"]
