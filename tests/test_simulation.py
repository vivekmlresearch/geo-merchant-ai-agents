import asyncio
from server import review, simulation


def test_parallel_scenarios(monkeypatch):
    def forbidden(*args):
        raise AssertionError("Tenant data accessed")
    monkeypatch.setattr(review, "snapshot", forbidden)

    async def exercise():
        lab = simulation.Lab()
        for cycle in (1,2):
            lab.cycle = cycle
            await asyncio.gather(*(lab.run(i,review.ORDER) for i in range(3)))
        assert lab.checks == 120 and not lab.errors
        assert len({c["id"] for r in lab.history for c in r["customers"]}) == lab.sessions
        for run in lab.history:
            assert [r["key"] for r in run["reviews"]] == review.ORDER
            assert all(r["status"]=="completed" for r in run["reviews"]), [r for r in run["reviews"] if r["status"]!="completed"]
        await lab.run(0, ["pricing","ceo"])
        assert "1 checks" in lab.history[0]["reviews"][-1]["finding"]
        await lab.run(0, ["ceo"])
        assert lab.history[0]["reviews"][0]["status"]=="needs_input"
    asyncio.run(exercise())


def test_schedule_is_local_and_singleton(monkeypatch):
    from fastapi.testclient import TestClient
    from server import app
    monkeypatch.setenv("AUTH_MODE", "none")
    monkeypatch.setenv("MV_LOCAL_ONLY", "1")
    monkeypatch.setenv("MV_BATCH","0")
    runs = []

    async def record(uid, run):
        runs.append(run)

    monkeypatch.setattr(app.ledger, "persist", record)
    monkeypatch.setattr(review, "snapshot", lambda uid: simulation.scenario(0,1)[0])
    async def reserve(uid, store):
        pass
    monkeypatch.setattr(app.twin, "consume_plan", reserve)
    app.app.dependency_overrides[app.user] = lambda: "local:127.0.0.1"
    try:
        with TestClient(app.app, base_url="http://localhost", client=("127.0.0.1",8888)) as client:
            assert client.post("/v1/schedule/start").status_code == 403
            client.headers.update({"x-mv-control":"local"})
            for _ in range(2):
                assert client.post("/v1/schedule/start").json()["enabled"]
            import time
            for _ in range(100):
                if runs:
                    break
                time.sleep(.05)
            assert not client.post("/v1/schedule/stop").json()["enabled"]
            assert len(runs)==1 and len(runs[0]["reviews"])==20
            assert client.post("/v1/simulation?role=customer&action=stop").json()["active"] == sorted(set(review.ORDER)-{"customer"})
    finally:
        app.app.dependency_overrides.pop(app.user)
