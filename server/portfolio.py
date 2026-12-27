"""Tenant-owned portfolio. Compare revisions before committing a merchant edit."""
import json
import os
from datetime import date, datetime, timezone
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import Field, model_validator

from geo_agent import trace
from . import merchant, ledger
from .merchant import Input, Name


class Site(Input):
    id: str = Field(pattern="^[a-f0-9]{32}$")
    name: Name
    area: Name
    region: Name
    lat: float = Field(ge=-90, le=90)
    lng: float = Field(ge=-180, le=180)
    sku: Name
    stock: int = Field(ge=0, le=10**8)
    online: int = Field(ge=0, le=10**8)
    threshold: int = Field(ge=0, le=10**8)
    website: str = Field(max_length=200, pattern=r"^(https://[^\s]+)?$")
    hours: str = Field(max_length=100)


class Campaign(Input):
    site: str
    channel: Literal["Local inventory ads", "Performance Max", "Maps ads"]
    day: str
    currency: str = Field(pattern="^[A-Z]{3}$")
    spend: float = Field(gt=0, le=1e10)
    revenue: float = Field(ge=0, le=1e10)
    clicks: int = Field(ge=0, le=10**9)
    visits: int = Field(ge=0, le=10**9)

    @model_validator(mode="after")
    def past(self):
        if date.fromisoformat(self.day) > date.today():
            raise ValueError("Report historical results only")
        return self


class Feedback(Input):
    run: str = Field(pattern="^[a-f0-9]{32}$")
    role: Name
    choice: Literal["Useful", "Dismissed", "Adopted"]


class Change(Input):
    version: int = Field(ge=0)
    item: Site | Campaign | Feedback


def merge(current, change):
    if current.get("version", 0) != change.version:
        raise HTTPException(409, "Portfolio changed. Reload before saving.")
    item = change.item
    if isinstance(item, Site):
        group, key = "sites", item.id
    elif isinstance(item, Campaign):
        if item.site not in current.get("sites", {}):
            raise HTTPException(422, "Unknown location")
        group, key = "ads", f"{item.site}-{item.day}-{item.channel}"
    else:
        group, key = "feedback", item.run+"-"+item.role
    current.setdefault(group, {})[key] = dict(**item.model_dump(), updated=datetime.now(timezone.utc).isoformat())
    current["version"] = change.version + 1
    if len(json.dumps(current).encode()) > 800000:
        raise HTTPException(413, "Portfolio storage limit reached")
    return current


def commit(uid, change):
    if os.getenv("K_SERVICE") or os.getenv("MERCHANT_DATABASE"):
        from google.cloud import firestore
        db = merchant.firestore()
        doc = db.collection("merchants").document(merchant.tenant(uid)).collection("records").document("portfolio")

        @firestore.transactional
        def update(tx):
            value = merge(doc.get(transaction=tx).to_dict() or {}, change)
            tx.set(doc, value)
            return value
        return update(db.transaction())
    owner = merchant.tenant(uid)
    with merchant._db_lock, merchant.local_db() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT v FROM records WHERE owner=? AND k='portfolio'", (owner,)).fetchone()
        value = merge(json.loads(row[0]) if row else {}, change)
        db.execute("INSERT OR REPLACE INTO records VALUES (?,?,?)", (owner,"portfolio",json.dumps(value)))
        return value


def routes(user):
    router = APIRouter()

    @router.get("/v1/portfolio")
    def read(uid=Depends(user)):
        return merchant.record(uid, "portfolio")

    @router.post("/v1/portfolio")
    def save(change: Change, uid=Depends(user)):
        item = change.item
        if isinstance(item, Feedback):
            if not any(r["id"] == item.run and any(x["key"] == item.role for x in r.get("reviews", []))
                       for r in ledger.recent(uid)):
                raise HTTPException(422, "Select a recommendation from recent history.")
            trace.relate(item.run)
        trace.mark("source", type(item).__name__ + " / merchant submission")
        value = commit(uid, change)
        trace.mark("result", "Saved revision " + str(value["version"]))
        return value

    return router
