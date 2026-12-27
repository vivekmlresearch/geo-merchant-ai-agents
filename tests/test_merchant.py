import json
import time
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from server import merchant
from server.app import app, identity


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv("MERCHANT_DB_PATH", str(tmp_path / "test.db"))
    monkeypatch.delenv("MERCHANT_DATABASE", raising=False)
    monkeypatch.setenv("AUTH_MODE", "firebase")
    monkeypatch.setenv("REQUIRE_SUBSCRIPTION", "1")
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()
    merchant.local_db().close()
    merchant._local_db.cache_clear()


URL = "/v1/merchant"


def test_isolation(client):
    assert client.get(URL).status_code == 401
    app.dependency_overrides[identity] = lambda: "first"
    profile = {"name": "Bakery", "category": "Food", "area": "Pune"}
    assert client.put(URL+"/profile", json={**profile, "uid": "other"}).status_code == 422
    assert client.put(URL+"/profile", json=profile).is_success
    day = {"day": "2025-01-01", "views": 12, "calls": 1, "visits": 3}
    for bad in [{"day": "2025-02-30"}, {"views": -1}, {"calls": True}]:
        assert client.put(URL+"/metrics", json=day | bad).status_code == 422
    assert client.put(URL+"/metrics", json=day).is_success
    assert client.put(URL+"/metrics", json=day).is_success
    merchant.record("first", "billing", {"status": "active"})
    assert client.get(URL).json()["history"] == [day]
    assert client.post(URL+"/reviews", json={"comments": ["Slow service"]}).json()["themes"]["Wait times"] == 1
    app.dependency_overrides[identity] = lambda: "second"
    d = client.get(URL+"?uid=first").json()
    assert not d["profile"] and not d["history"] and d["subscription"] == "inactive"
    assert client.post(URL+"/reviews", json={"comments": ["slow"]}).status_code == 402
    assert client.post("/v1/ask", json={"question": "Find cafes in Pune"}).status_code == 402


def test_stripe(client, monkeypatch):
    import stripe
    for name in ("STRIPE_SECRET_KEY", "STRIPE_WEBHOOK_SECRET", "STRIPE_PRICE_ID"):
        monkeypatch.setenv(name, "test")
    merchant.record("one", "customer", {"id": "cus_1"})
    body = json.dumps({"object": "event", "id": "evt_1", "type": "customer.subscription.updated",
                       "data": {"object": {"object": "subscription", "customer": "cus_1",
                                            "metadata": {"owner": "one"}}}})
    assert client.post(URL+"/stripe", content=body).status_code == 400
    stamp = int(time.time())
    sig = stripe.WebhookSignature._compute_signature(f"{stamp}.{body}", "test")
    headers = {"stripe-signature": f"t={stamp},v1={sig}"}
    subs = [SimpleNamespace(status="active", metadata={"owner": "one"})]
    monkeypatch.setattr(stripe.Subscription, "list", lambda **kw: SimpleNamespace(data=subs))
    for _ in range(2):
        assert client.post(URL+"/stripe", content=body, headers=headers).is_success
    assert merchant.record("one", "billing")["status"] == "active"
    subs.clear()
    assert client.post(URL+"/stripe", content=body, headers=headers).is_success
    assert merchant.record("one", "billing")["status"] == "inactive"


def test_compare_and_recommend(client, monkeypatch):
    app.dependency_overrides[identity] = lambda: "one"
    merchant.record("one", "billing", {"status": "active"})
    monkeypatch.delenv("GOOGLE_PLACES_SERVER_KEY", raising=False)
    body = {"category": "cafe", "first": "Pune", "second": "Pune"}
    assert client.post(URL+"/compare", json=body).status_code == 422
    assert client.post(URL+"/compare", json=body | {"second": "Dubai"}).status_code == 503
    assert client.post(URL+"/recommend").status_code == 422
