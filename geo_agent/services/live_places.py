"""Live merchant discovery. Keep Places results out of model history and shared caches."""
import math
import os
import re

import httpx

from ..tools.common import feature

URL = "https://places.googleapis.com/v1/places:searchText"
FIELDS = "places.id,places.displayName,places.formattedAddress,places.location,places.attributions"


def search_local_businesses(query: str) -> dict:
    """Request a map of businesses by category or name and explicit locality, e.g. cafes in Pune."""
    query = " ".join(query.split())
    if not 3 <= len(query) <= 300:
        return {"status": "error", "message": "Specify a business type and location."}
    return {"status": "requested", "query": query}


def parse(text):
    match = re.fullmatch(r"(?:find|show(?: me)?|search for|list|where are) (.+? (?:in|near|around) .+?)[?]?", text.strip(), re.I)
    if match and not re.search(r"\b(densest|density|traffic|bottlenecks|utility|observations|minutes|coverage|dispatch|deliveries|compare)\b", text, re.I):
        return match[1]
    return None


def reply(answer, pins=None, unavailable=False):
    return {"unavailable": unavailable, "answer": answer, "path": "lookup", "layers": {"businesses": pins} if pins else {}}


async def search(query):
    key = os.getenv("GOOGLE_PLACES_SERVER_KEY", "").strip()
    if not key:
        return reply("Live search is unavailable. Configure the server key for Places API (New).", unavailable=True)
    if not 3 <= len(query) <= 300:
        return reply("Enter a business type and city in 3 to 300 characters.")
    try:
        async with httpx.AsyncClient(timeout=8) as client:
            response = await client.post(URL, headers={"X-Goog-Api-Key": key, "X-Goog-FieldMask": FIELDS},
                                         json={"textQuery": query, "pageSize": 10})
            response.raise_for_status()
            pins = []
            seen = set()
            for p in response.json().get("places", [])[:10]:
                if not isinstance(p.get("id"), str) or not p["id"].strip() or p["id"] in seen:
                    continue
                if not isinstance(p.get("displayName", {}).get("text"), str) or not p["displayName"]["text"].strip():
                    continue
                lat, lng = p["location"]["latitude"], p["location"]["longitude"]
                if not all(type(x) in (int, float) and math.isfinite(x) for x in (lat, lng)):
                    continue
                if not (-90 <= lat <= 90 and -180 <= lng <= 180):
                    continue
                seen.add(p["id"])
                credits = [a["provider"] for a in p.get("attributions", []) if a.get("provider")]
                pins.append(feature({"type": "Point", "coordinates": [lng, lat]},
                                    label=p["displayName"]["text"], address=p.get("formattedAddress", ""),
                                    place_id=p["id"], credits=credits, source="google_maps"))
    except (httpx.HTTPError, KeyError, ValueError, TypeError, AttributeError):
        return reply("Google Places is unavailable. Check API access, billing and quota, then retry.", unavailable=True)
    if not pins:
        return reply("Google Maps returned no matches. Try a more specific city or neighborhood.")
    return reply(f"Google Maps returned {len(pins)} matches for {query}. These ranked results may omit other businesses.", pins)
