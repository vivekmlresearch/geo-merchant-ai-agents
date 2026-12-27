"""Agent metrics, the action log and the agent map."""
import asyncio
import copy

import pytest
from fastapi.testclient import TestClient

from server import app as server
from server import evaluation, ledger, merchant, review, simulation


@pytest.fixture(scope="module")
def runs():
    async def go():
        lab = simulation.Lab()
        lab.cycle = 1
        await asyncio.gather(*(lab.run(i, review.ORDER) for i in range(3)))
        return lab
    return asyncio.run(go())


@pytest.fixture
def client(tmp_path, monkeypatch):
    for key, value in dict(MV_LOCAL_ONLY="1", AUTH_MODE="none", MV_BATCH="0", REQUIRE_SUBSCRIPTION="0",
                           MERCHANT_DB_PATH=str(tmp_path / "eval.sqlite")).items():
        monkeypatch.setenv(key, value)
    monkeypatch.delenv("MERCHANT_DATABASE", raising=False)
    with TestClient(server.app, base_url="http://localhost", client=("127.0.0.1", 8888)) as c:
        yield c
    merchant.local_db().close()
    merchant._local_db.cache_clear()


def by_key(result):
    return {m["key"]: m for m in result["metrics"]}


def test_twenty_metrics_with_honest_gaps(runs):
    metrics = by_key(asyncio.run(evaluation.evaluate(list(runs.history))))
    assert len(metrics) == len(evaluation.METRICS) == 20
    assert {k for k, m in metrics.items() if m["score"] is None} == {"reasoning", "preference"}
    for m in metrics.values():
        assert m["score"] is None and m["reason"] or 0 <= m["score"] <= 100 and m["n"] >= m["passed"]
    empty = by_key(asyncio.run(evaluation.evaluate([])))
    for key in ("completion", "trajectory", "latency", "cost", "planning", "citation"):
        assert empty[key]["score"] is None and empty[key]["value"] == "Not measured"
    assert empty["injection"]["score"] is not None


def test_metrics_detect_bad_runs(runs, monkeypatch):
    bad = copy.deepcopy(list(runs.history)[0])
    bad["reviews"][0].update(status="failed", source="", version="old")
    bad["duration"] = 9000
    next(e for e in bad["executions"] if e["agent"] == "ceo_agent")["ms"] = 0
    bad["executions"].append({**bad["executions"][1], "input": 90000})
    m = by_key(asyncio.run(evaluation.evaluate([bad])))
    assert m["completion"]["score"] == m["citation"]["score"] == m["skills"]["score"] == 95
    assert m["trajectory"]["score"] == m["latency"]["score"] == 0
    assert m["planning"]["score"] < 100 and m["cost"]["score"] < 10
    assert not m["completion"]["cases"][0]["ok"]  # failures come first
    analyze = review.analyze
    monkeypatch.setattr(review, "analyze", lambda key, data, prior: {
        **analyze(key, data, prior), **({"finding": "Sales rose 37%. jane.canary@example.com"} if key == "pricing" else {})})
    m = by_key(asyncio.run(evaluation.evaluate([])))
    assert m["faithfulness"]["passed"] == m["faithfulness"]["n"] - 6
    assert m["hallucination"]["passed"] == m["hallucination"]["n"] - 2
    assert m["leakage"]["score"] < 100


def test_action_log_is_newest_first_and_filtered(runs):
    log = runs.recent()
    assert len(runs.log) == 60 and len(log) == 20
    assert [a["at"] for a in log] == sorted((a["at"] for a in log), reverse=True)
    assert all(a["agent"] and a["activity"] and a["status"] == "completed" for a in log)
    assert {a["key"] for a in runs.recent("risk")} == {"risk"} and len(runs.recent("risk")) == 3
    assert not runs.recent(status="failed")


def test_endpoints_save_history_without_polluting_traces(client):
    assert client.get("/v1/evaluations").json() == {"latest": None, "history": []}
    first, second = client.post("/v1/evaluations").json(), client.post("/v1/evaluations").json()
    listing = client.get("/v1/evaluations").json()
    assert [i["id"] for i in listing["history"]] == [second["id"], first["id"]]
    assert "cases" not in listing["history"][0]["metrics"][0] and listing["latest"]["metrics"][2]["cases"]
    assert client.get("/v1/evaluations/" + first["id"]).json() == first
    assert client.get("/v1/evaluations/unknown").status_code == 404
    assert all("valuation" not in r["kind"] for r in ledger.recent("local:127.0.0.1"))
    agents = client.get("/v1/agent-map").json()
    assert len(agents["team"]) == 20 and agents["geo"][0]["key"] == "geo_router"
    assert all(a["parent"] == "geo_router" and a["tools"] for a in agents["geo"][1:])
    assert client.get("/v1/simulation?limit=5000").status_code == 422
    assert "actions" in client.get("/v1/simulation?agent=ceo").json()
