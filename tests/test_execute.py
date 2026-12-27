import json
import pytest
from fastapi.testclient import TestClient

from server import merchant, review
from server.app import app
from geo_agent.commerce import ROLES


@pytest.fixture
def client(monkeypatch, tmp_path):
    monkeypatch.setenv("MV_LOCAL_ONLY", "1")
    monkeypatch.setenv("AUTH_MODE", "firebase")
    monkeypatch.setenv("REQUIRE_SUBSCRIPTION", "0")
    monkeypatch.setenv("MERCHANT_DB_PATH", str(tmp_path/"full.sqlite"))
    monkeypatch.delenv("MERCHANT_DATABASE", raising=False)
    monkeypatch.setattr("server.app.authenticate", lambda token, host: token)
    with TestClient(app, headers={"authorization": "review-owner"}) as c:
        yield c
    merchant.local_db().close()
    merchant._local_db.cache_clear()


def execute(client):
    response = client.post("/v1/execute")
    events = [json.loads(line) for line in response.text.splitlines()]
    assert events[0]["id"] == response.headers["x-trace-id"]
    assert len(events) == 22, str(events[-1])[:800]
    run = events[-1]["run"]
    assert len(run["agents"]) == 20
    assert [r["key"] for r in run["reviews"]] == review.ORDER
    assert set(review.ORDER) == set(ROLES)
    return run


def test_empty(client):
    run = execute(client)
    assert run["status"] == "completed"
    assert any(r["status"] == "needs_input" for r in run["reviews"])
    assert client.get("/v1/traces").json()[0]["id"] == run["id"]
    assert client.get("/v1/traces",headers={"authorization":"review-other"}).json() == []


def test_saved_plan(client):
    data = dict(question="secret private question", price=120, cost=90, fixed=100,
                stock=50, demand=40, budget=5000, proposed=130, expected=43, capacity=10, rival=120)
    d = client.post("/v1/twin/plan",json=data).json()
    run = execute(client)
    assert run["proposal"]==d["id"]
    assert "secret private" not in str(run)
    assert all(x["status"]!="failed" for x in run["reviews"])
    assert "0.10" in next(x for x in run["reviews"] if x["key"]=="competitor")["finding"]
    assert not merchant.record("review-owner","target")


def test_fault(client, monkeypatch):
    original=review.analyze
    def faulty(role, data, prior):
        if role=="pricing":
            raise RuntimeError("do not leak")
        return original(role, data, prior)
    monkeypatch.setattr(review,"analyze",faulty)
    run=execute(client)
    assert run["status"]=="failed" and "do not leak" not in str(run)
    assert run["reviews"][-1]["agent"]=="CEO"


def test_catalog_and_stack(client):
    catalog=client.get("/technologies.json").json()
    assert len(catalog)==58 and len({x["category"] for x in catalog})==4
    counts=dict(checked=3,title=0,price=1,availability=0,issues=0)
    assert client.post("/v1/merchant/catalog-summary",json=counts | {"price":4}).status_code==422
    assert client.post("/v1/merchant/catalog-summary",json=counts).is_success
    run=execute(client)
    digital=next(r for r in run["reviews"] if r["key"]=="digital-commerce")
    assert digital["status"]=="completed" and "3 products" in digital["finding"]
    assert {n for s in run["steps"] for n in s.get("tech",[])}=={1,2,3,34,42}


def test_results_stream_before_slowest_peer(monkeypatch):
    import asyncio
    import threading
    from geo_agent import trace
    from server.simulation import scenario

    original = review.analyze
    release = threading.Event()

    def blocked(key, data, prior):
        if key == "governance":
            assert release.wait(8)
        return original(key, data, prior)

    monkeypatch.setattr(review, "analyze", blocked)

    async def exercise():
        token = trace.begin("Streaming check")
        try:
            stream = review.execute(None, scenario(0, 1)[0])
            rows = []
            try:
                for _ in range(18):
                    rows.append(await asyncio.wait_for(anext(stream), 5))
                assert not {"governance", "ceo"} & {r["key"] for r in rows}
            finally:
                release.set()
            rows.extend([row async for row in stream])
            assert [r["key"] for r in rows[-2:]] == ["governance", "ceo"]
            assert all(r["status"] == "completed" for r in rows)
            assert [r["key"] for r in trace.snapshot()["reviews"]] == review.ORDER
        finally:
            trace.current.reset(token)

    asyncio.run(exercise())


def test_portfolio_evidence(client):
    site = dict(id="a"*32, name="Main",region="West",area="Center",lat=12.1,lng=2.1,
                sku="X",stock=3,online=6,threshold=4,hours="",website="")
    url = "/v1/portfolio"
    payload = dict(version=0,item=site)
    assert client.post(url,json=payload).json()["version"] == 1
    assert client.get(url,headers={"authorization":"other"}).json() == {}
    assert client.post(url,json=payload).status_code == 409
    ad = dict(site=site["id"],channel="Maps ads",day="2024-01-01",currency="USD",spend=30,
              revenue=5,clicks=10,visits=2)
    assert client.post(url,json=dict(version=1,item=ad)).status_code == 200
    result = execute(client)
    rows = {r["key"]:r for r in result["reviews"]}
    for key in ["location","inventory","marketing"]:
        assert rows[key]["source"].endswith("revision 2")
        assert rows[key]["version"]
    assert "1 stock mismatches" in rows["inventory"]["finding"]
    vote = dict(run=result["id"],role="inventory",choice="Adopted")
    assert client.post(url,json=dict(version=2,item=vote)).status_code == 200
    assert client.post(url,json=dict(version=0,item=vote),headers={"authorization":"other"}).status_code == 422
