from fastapi.testclient import TestClient
import pytest

from server import merchant
from server.app import app
from geo_agent import customer


@pytest.fixture
def traced(tmp_path, monkeypatch):
    monkeypatch.setenv("MV_LOCAL_ONLY", "1")
    monkeypatch.setenv("AUTH_MODE", "firebase")
    monkeypatch.setenv("REQUIRE_SUBSCRIPTION", "0")
    monkeypatch.setenv("GEO_AGENT_DEMO", "0")
    monkeypatch.setenv("MERCHANT_DB_PATH", str(tmp_path/"traces.sqlite"))
    monkeypatch.delenv("MERCHANT_DATABASE", raising=False)
    monkeypatch.delenv("MV_GEMMA_MODEL", raising=False)
    monkeypatch.setattr("server.app.authenticate", lambda header, host: header)
    with TestClient(app, headers={"authorization":"owner-one"}) as c:
        yield c
    merchant.local_db().close()
    merchant._local_db.cache_clear()


def test_customer_experiments():
    days = [{"visits": 2, "day": "2026-01-03", "calls": 0, "views": 25},
            {"visits": 6, "day": "2026-01-02", "calls": 3, "views": 33}]
    ideas = customer.ideas({"phone": "listed", "hours": "listed"}, days, None)
    assert "from 6" in ideas[0]["basis"]
    assert all(i["measure"] and i["link"].startswith("/") for i in ideas)
    assert "missing" in customer.ideas({}, [], None)[0]["basis"]


def test_agent_history(traced):
    r = traced.post("/v1/merchant/ideas")
    assert set(r.json()["agents"]) == {"customer", "marketing"}
    runs = traced.get("/v1/traces").json()
    assert len(runs)==1 and r.headers["x-trace-id"] == runs[0]["id"]
    assert set(runs[0]["agents"]) == {"Customer","Marketing"}
    assert "mv-customer" in str(runs)
    assert not traced.get("/v1/traces", headers={"authorization":"owner-two"}).json()
    assert traced.post("/v1/twin/plan", json={}).status_code == 422
    assert traced.get("/v1/traces").json()[0]["status"] == "failed"


def test_stream_and_privacy(traced):
    response = traced.post("/v1/agui",json={"messages":[{"role":"user","content":"customer private-prompt-555"}]})
    assert "RUN_FINISHED" in response.text
    bad = traced.post("/v1/agui",json={"messages":[]})
    assert "RUN_ERROR" in bad.text
    traced.post("/v1/merchant/reviews", json={"comments":["private-comment-123"]})
    runs = traced.get("/v1/traces").json()
    assert all(secret not in str(runs) for secret in ("private-prompt-555","private-comment-123","owner-one"))
    assert any(r["id"] == bad.headers["x-trace-id"] and r["status"] == "failed" for r in runs)
    assert any("Customer" in r["agents"] for r in runs)


def test_every_specialist_executes_and_traces_its_skill():
    import asyncio
    from geo_agent import commerce, trace

    async def check():
        for key, role in commerce.ROLES.items():
            token = trace.begin("Specialist test")
            try:
                report = await commerce.consult(key, focus=key)
                run = trace.snapshot()
                assert report["agents"][0] == key and report["notes"][0].startswith(role["name"])
                assert run["agents"][0] == role["name"]
                assert any(s.get("skill") == "mv-"+key for s in run["steps"])
                assert 2 <= len(run["agents"]) <= 3
            finally:
                trace.current.reset(token)
    asyncio.run(check())


def test_plan_approval_and_outcome_linked(traced):
    body = dict(question="Check inventory and pricing", price=120, cost=90, fixed=100,
                stock=50, demand=40, budget=5000, proposed=130, expected=43, capacity=10)
    plan = traced.post("/v1/twin/plan", json=body).json()
    assert traced.post("/v1/twin/approve/"+plan["id"]).is_success
    assert traced.post("/v1/twin/outcome/"+plan["id"], json={"actual": 1600}).is_success
    linked = [r for r in traced.get("/v1/traces").json() if r.get("proposal") == plan["id"]]
    assert {r["kind"] for r in linked} == {"Scenario comparison", "Target approval", "Outcome recorded"}
