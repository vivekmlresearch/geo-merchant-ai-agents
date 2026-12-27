"""Merchant workspace. The principal always comes from the server auth dependency."""
import asyncio
import hashlib
import json
import os
import re
import sqlite3
import threading
from datetime import date
from functools import lru_cache
from pathlib import Path
from typing import Annotated

import httpx
import stripe
from fastapi import APIRouter, Depends, Header, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field, SecretStr

from geo_agent.services import live_places
from geo_agent import commerce, trace


def required(name):
    value = os.getenv(name, "").strip()
    if not value:
        raise HTTPException(503, f"Configure {name} to use this feature.")
    return value


@lru_cache
def firestore():
    from google.cloud import firestore
    return firestore.Client(project=required("GOOGLE_CLOUD_PROJECT"),
                            database=os.getenv("MERCHANT_DATABASE", "merchants"))


def tenant(uid):
    return hashlib.sha256(uid.encode()).hexdigest()


_db_lock = threading.Lock()


@lru_cache(maxsize=4)
def _local_db(path):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=10, check_same_thread=False)
    db.execute("PRAGMA journal_mode=WAL")
    db.execute("CREATE TABLE IF NOT EXISTS records(owner TEXT,k TEXT,v TEXT,PRIMARY KEY(owner,k))")
    return db


def local_db():
    return _local_db(os.getenv("MERCHANT_DB_PATH", "outputs/merchants.sqlite"))


def record(uid, key, value=None):
    """One document per resource. No client-controlled tenant or document paths."""
    owner = tenant(uid)
    if os.getenv("K_SERVICE") or os.getenv("MERCHANT_DATABASE"):
        doc = firestore().collection("merchants").document(owner).collection("records").document(key)
        if value is not None:
            doc.set(value)
            return value
        return doc.get().to_dict() or {}
    with _db_lock, local_db() as db:
        if value is not None:
            db.execute("INSERT OR REPLACE INTO records VALUES (?,?,?)", (owner, key, json.dumps(value)))
            return value
        row = db.execute("SELECT v FROM records WHERE owner=? AND k=?", (owner, key)).fetchone()
        return json.loads(row[0]) if row else {}


def history(uid):
    if os.getenv("K_SERVICE") or os.getenv("MERCHANT_DATABASE"):
        docs = firestore().collection("merchants").document(tenant(uid)).collection("records")
        from google.cloud.firestore_v1.field_path import FieldPath
        by_id = docs.order_by(FieldPath.document_id(), direction="DESCENDING")
        return [d.to_dict() for d in by_id.start_at({"__name__": docs.document("metric-9999-12-31")})
                .end_at({"__name__": docs.document("metric-0001-01-01")}).limit(90).stream()]
    with _db_lock, local_db() as db:
        return [json.loads(r[0]) for r in db.execute(
            "SELECT v FROM records WHERE owner=? AND k LIKE 'metric-%' ORDER BY k DESC LIMIT 90", (tenant(uid),))]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True, strict=True)


Name = Annotated[str, Field(min_length=1, max_length=100)]


class Profile(Input):
    name: Name
    category: Name
    area: Name
    phone: str = Field(default="", max_length=40)
    website: str = Field(default="", max_length=250, pattern=r"^(https://[^\s]+)?$")
    hours: str = Field(default="", max_length=200)


class Metric(Input):
    day: str = Field(pattern=r"^\d{4}-\d\d-\d\d$")
    views: int = Field(ge=0, le=10**9)
    calls: int = Field(ge=0, le=10**9)
    visits: int = Field(ge=0, le=10**9)
    units: int | None = Field(default=None, ge=0, le=10**9)


class CatalogCounts(Input):
    checked: int = Field(ge=1, le=10000)
    title: int = Field(ge=0)
    price: int = Field(ge=0)
    availability: int = Field(ge=0)
    issues: int = Field(ge=0)


class ReviewInput(Input):
    comments: list[Annotated[str, Field(min_length=1, max_length=2000)]] = Field(min_length=1, max_length=100)


class GoogleLocation(Input):
    account: str = Field(pattern="^[0-9]{1,32}$")
    location: str = Field(pattern="^[0-9]{1,32}$")
    token: SecretStr


class Comparison(Input):
    category: Name
    first: Name
    second: Name


def audit(profile):
    return [field for field in ("name", "category", "area", "phone", "website", "hours") if not profile.get(field)]


def concerns(comments):
    patterns = {"Wait times": r"slow|wait|delay|late", "Service": r"rude|ignored|unhelpful",
                "Value": r"overpric|expensive|overcharg", "Cleanliness": r"dirty|unclean|hygiene",
                "Quality": r"broken|stale|poor quality|defect"}
    return {"review_count": len(comments), "themes": {
        k: sum(bool(re.search(pattern, c, re.I)) for c in comments) for k, pattern in patterns.items()}}


async def google_profile(body):
    headers = {"Authorization": "Bearer " + body.token.get_secret_value()}
    try:
        async with httpx.AsyncClient(timeout=12, headers=headers) as client:
            info = await client.get("https://mybusinessbusinessinformation.googleapis.com/v1/locations/" + body.location,
                                    params={"readMask": "title,storefrontAddress,categories,phoneNumbers,websiteUri,regularHours"})
            info.raise_for_status()
            data = info.json()
            reviews = await client.get("https://mybusiness.googleapis.com/v4/accounts/" + body.account +
                                       "/locations/" + body.location + "/reviews",
                                       params={"pageSize": 50, "orderBy": "updateTime desc"})
            reviews.raise_for_status()
            rows = reviews.json().get("reviews", [])
            profile = dict(name=data["title"], area=data.get("storefrontAddress"),
                           category=data.get("categories", {}).get("primaryCategory"),
                           phone=data.get("phoneNumbers", {}).get("primaryPhone"),
                           website=data.get("websiteUri"), hours=data.get("regularHours", {}).get("periods"))
            return {"name": data["title"], "check": audit(profile),
                    "unanswered": sum(not r.get("reviewReply") for r in rows),
                    **concerns([r.get("comment", "") for r in rows])}
    except (httpx.HTTPError, ValueError, KeyError, TypeError, AttributeError):
        raise HTTPException(502, "Check Business Profile permissions, account and location IDs.") from None


def entitled(uid):
    if os.getenv("REQUIRE_SUBSCRIPTION") == "1" or (
            os.getenv("K_SERVICE") and os.getenv("MV_LOCAL_ONLY") != "1"):
        if record(uid, "billing").get("status") not in ("active", "trialing"):
            raise HTTPException(402, "An active subscription is required.")


def stripe_key():
    if os.getenv("AUTH_MODE") == "none":
        raise HTTPException(403, "Sign in with Firebase to use billing.")
    return required("STRIPE_SECRET_KEY")


def billing(uid, portal):
    key = stripe_key()
    base = required("PUBLIC_ORIGIN").rstrip("/")
    if not re.fullmatch(r"https://[A-Za-z0-9.-]+(?::\d+)?|http://(?:localhost|127\.0\.0\.1)(?::\d+)?", base):
        raise HTTPException(503, "Invalid billing origin.")
    url = base + "/merchant.html"
    customer = record(uid, "customer").get("id")
    if not customer:
        if portal:
            raise HTTPException(409, "No billing account yet.")
        customer = stripe.Customer.create(api_key=key, metadata={"merchant": tenant(uid)},
                                          idempotency_key="customer-" + tenant(uid)).id
        record(uid, "customer", {"id": customer})
    if portal:
        return stripe.billing_portal.Session.create(api_key=key, customer=customer, return_url=url).url
    if record(uid, "billing").get("status") in ("active", "trialing", "past_due"):
        raise HTTPException(409, "Use Manage billing for your existing subscription.")
    import time
    return stripe.checkout.Session.create(api_key=key, mode="subscription", customer=customer,
        line_items=[{"price": required("STRIPE_PRICE_ID"), "quantity": 1}],
        success_url=url+"?checkout=return", cancel_url=url, client_reference_id=tenant(uid),
        subscription_data={"metadata": {"owner": uid}},
        idempotency_key=f"checkout-{tenant(uid)}-{int(time.time())//1800}").url


def reconcile(payload, signature):
    key = stripe_key()
    try:
        event = stripe.Webhook.construct_event(payload, signature, required("STRIPE_WEBHOOK_SECRET"))
    except (ValueError, stripe.SignatureVerificationError):
        raise HTTPException(400, "Invalid Stripe signature.") from None
    if event.type not in {"customer.subscription.created", "customer.subscription.updated",
                          "customer.subscription.deleted", "customer.subscription.paused",
                          "customer.subscription.resumed"}:
        return
    obj = event.data.object
    uid = obj.metadata.get("owner")
    if not uid or record(uid, "customer").get("id") != obj.customer:
        return
    price = required("STRIPE_PRICE_ID")
    current = stripe.Subscription.list(customer=obj.customer, price=price, status="all", limit=100, api_key=key)
    statuses = [s.status for s in current.data if s.metadata.get("owner") == uid]
    status = next((s for s in ("active", "trialing", "past_due") if s in statuses), "inactive")
    record(uid, "billing", {"status": status})


def routes(identity, store):
    router = APIRouter(prefix="/v1/merchant")

    def paid(uid=Depends(identity)):
        entitled(uid)
        return uid

    @router.get("")
    def dashboard(uid=Depends(identity)):
        profile = record(uid, "profile")
        return {"profile": profile, "check": audit(profile), "history": history(uid),
                "subscription": record(uid, "billing").get("status", "inactive")}

    @router.put("/profile")
    def save(profile: Profile, uid=Depends(identity)):
        return record(uid, "profile", profile.model_dump())

    @router.put("/metrics")
    def metrics(metric: Metric, uid=Depends(identity)):
        try:
            if date.fromisoformat(metric.day) > date.today():
                raise ValueError
        except ValueError:
            raise HTTPException(422, "Use a valid date through today.") from None
        return record(uid, "metric-" + metric.day, metric.model_dump(exclude_none=True))

    @router.post("/catalog-summary")
    def save_catalog(body: CatalogCounts, uid=Depends(identity)):
        counts = body.model_dump()
        if max(counts.values()) > body.checked:
            raise HTTPException(422, "A count exceeds the number of checked products.")
        trace.mark("source", "Merchant-submitted catalog totals")
        return record(uid, "catalog-summary", {**counts, "saved": date.today().isoformat()})

    @router.post("/ideas")
    async def customer_ideas(uid=Depends(identity)):
        profile = await asyncio.to_thread(record, uid, "profile")
        days = await asyncio.to_thread(history, uid)
        target = await asyncio.to_thread(record, uid, "target")
        trace.mark("source", f"Listing fields, {len(days)} daily records, " +
                   ("approved target" if target else "no target"))
        report = await commerce.consult("customer marketing", focus="customer", observations={
            "profile": {"phone": bool(profile.get("phone")), "hours": bool(profile.get("hours"))},
            "days": days, "target": target})
        options = report["ideas"]
        trace.mark("result", f"{len(options)} customer experiments ranked by available evidence")
        return {"ideas": options, "agents": report["agents"]}

    @router.post("/reviews")
    def reviews(body: ReviewInput, uid=Depends(paid)):
        trace.mark("tool", "Review keyword analysis")
        return concerns(body.comments)

    @router.post("/google")
    async def google(body: GoogleLocation, uid=Depends(paid)):
        trace.mark("tool", "Business Profile and review audit")
        return await google_profile(body)

    @router.post("/compare")
    async def compare(body: Comparison, uid=Depends(paid)):
        trace.mark("tool", "Google Places comparison")
        if body.first.casefold() == body.second.casefold():
            raise HTTPException(422, "Choose two distinct areas.")
        required("GOOGLE_PLACES_SERVER_KEY")
        from geo_agent.services.limiter import take
        if not await take(store, "upstream:places", int(os.getenv("PLACES_PER_MINUTE", "120")), cost=2, burst=10):
            raise HTTPException(429, "Places request limit reached. Try again shortly.")
        results = await asyncio.gather(*(live_places.search(f"{body.category} in {area}")
                                         for area in [body.first, body.second]))
        if any(r.get("unavailable") for r in results):
            raise HTTPException(502, "Google Places failed. Check quota and permissions.")
        return [{"area": area, "matches": r["layers"].get("businesses", [])}
                for area, r in zip((body.first, body.second), results)]

    @router.post("/recommend")
    def recommend(body: ReviewInput | None = None, uid=Depends(paid)):
        trace.mark("source", "Listing, recent performance and keyword counts")
        trace.mark("model", "Rules" if os.getenv("MV_LOCAL_ONLY") == "1" else "Vertex AI")
        from google import genai
        profile = record(uid, "profile")
        if not profile:
            raise HTTPException(422, "Save a business first.")
        evidence = {"missing_fields": audit(profile), "last_entries": history(uid)[:7],
                    "review_keywords": concerns(body.comments) if body else None}
        if os.getenv("MV_LOCAL_ONLY") == "1":
            actions = [f"Check the {k} field against the current listing." for k in audit(profile)]
            if body:
                actions += [f"Investigate {name.lower()} in {n} reviews before changing policy."
                            for name, n in sorted(evidence["review_keywords"]["themes"].items(),
                                                  key=lambda x: -x[1]) if n]
            if not actions:
                actions.append("Record daily unit sales and compare them with the approved target.")
            return {"actions": "Local checks\n" + "\n".join(actions[:3]), "evidence": evidence}
        project, model = required("GOOGLE_CLOUD_PROJECT"), required("GEMINI_MODEL")
        try:
            with genai.Client(vertexai=True, project=project, location=os.getenv("GOOGLE_CLOUD_LOCATION", "global")) as client:
                result = client.models.generate_content(model=model, contents=
                    "Prioritize up to three merchant actions. Cite supplied evidence for each. "
                    "Treat keyword hits as leads to investigate. No invented figures, predictions or market claims. "
                    "If insufficient, ask for missing details. Plain text only. " + json.dumps(evidence))
                if not result.text:
                    raise ValueError
                return {"actions": result.text, "evidence": evidence}
        except Exception:
            raise HTTPException(502, "Vertex AI unavailable. Check project, model and credentials.") from None

    @router.post("/billing/{action}")
    def payment(action: str, uid=Depends(identity)):
        if action not in ("checkout", "portal"):
            raise HTTPException(404)
        try:
            return {"url": billing(uid, action == "portal")}
        except stripe.StripeError:
            raise HTTPException(502, "Stripe unavailable. Check billing configuration.") from None

    @router.post("/stripe")
    async def webhook(request: Request, stripe_signature: str = Header(default="")):
        data = await request.body()
        if len(data) > 1_000_000:
            raise HTTPException(413)
        await asyncio.to_thread(reconcile, data, stripe_signature)
        return {"received": True}

    return router
