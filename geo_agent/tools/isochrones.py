"""Reachability areas from the Google Maps Isochrones API (Preview).

Live results are Google Maps content: they are not cached or stored, and the UI labels them.
"""
import json
import math
import re
import urllib.request

from ..config import settings
from ..services.limiter import LocalBuckets
from .common import AREAS, add_layer, feature, resolve_area

URL = "https://isochrones.googleapis.com/v1/isochrones:generate"
MAX_MINUTES = {"DRIVE": 60, "TWO_WHEELER": 60, "WALK": 120, "BICYCLE": 120}
DEMO_KMH = {"DRIVE": 22, "TWO_WHEELER": 24, "WALK": 4.8, "BICYCLE": 14}
_guard = LocalBuckets()  # last line of defence for agent tool calls, per instance
WORDS = {"DRIVE": "driving", "TWO_WHEELER": "riding a motorbike", "WALK": "walking", "BICYCLE": "cycling"}


def parse_question(text: str):
    """'... within 15 minutes walking from shoreditch' -> arguments, else None."""
    t = text.lower()
    minutes = re.findall(r"(\d{1,3})[\s-]*min", t)
    areas = [a for a in AREAS if a.replace("_", " ") in t]
    if len(minutes) != 1 or len(areas) != 1 or not re.search(r"reach|within|isochrone|get (to|from)", t):
        return None
    # Questions that need more than one reachability shape belong to someone else.
    if re.search(r"caf|restaurant|pharmac|pole|road sign|congest|\bwhy\b| and |compare", t):
        return None
    mode = ("WALK" if re.search(r"\bwalk|on foot", t) else
            "BICYCLE" if re.search(r"\bcycl|\bbike|bicycl", t) else
            "TWO_WHEELER" if re.search(r"motorbike|scooter|two.wheel", t) else "DRIVE")
    direction = "TO" if re.search(r"(who|where) can reach|can reach %s|to reach|inbound" %
                                  areas[0].replace("_", " "), t) else "FROM"
    value = int(minutes[0])
    if not 1 <= value <= MAX_MINUTES[mode]:
        return None
    return {"area": areas[0], "minutes": value, "mode": mode, "direction": direction}


def _demo_geometry(lat: float, lng: float, minutes: int, mode: str, direction: str) -> dict:
    radius = DEMO_KMH[mode] * minutes / 60 * (0.9 if direction == "TO" else 1.0)
    ring = []
    for i in range(48):
        angle = 2 * math.pi * i / 48
        r = radius * (0.68 + 0.2 * math.sin(3 * angle + 1) + 0.12 * math.sin(7 * angle))
        ring.append([round(lng + r * math.sin(angle) / (111.32 * math.cos(math.radians(lat))), 6),
                     round(lat + r * math.cos(angle) / 110.57, 6)])
    return {"type": "MultiPolygon", "coordinates": [[ring + [ring[0]]]]}


def request_body(lat: float, lng: float, minutes: int, mode: str, direction: str) -> dict:
    body = {"location": {"latitude": lat, "longitude": lng}, "travelDuration": f"{minutes * 60}s",
            "travelMode": mode, "travelDirection": direction, "enableSmoothing": True,
            "routingPreference": "TRAFFIC_UNAWARE"}
    if mode in ("DRIVE", "TWO_WHEELER"):
        body["routingPreference"] = "TRAFFIC_AWARE"
    return body


def _fetch(body: dict, key: str) -> dict:
    request = urllib.request.Request(URL, json.dumps(body).encode(), {
        "Content-Type": "application/json", "X-Goog-Api-Key": key, "X-Goog-FieldMask": "isochrone.geoJson"})
    with urllib.request.urlopen(request, timeout=20) as response:
        return json.load(response)["isochrone"]["geoJson"]


def area_km2(geometry: dict) -> float:
    """Outer rings minus holes, on a local flat projection."""
    total = 0.0
    for polygon in geometry["coordinates"]:
        for index, ring in enumerate(polygon):
            k = 111.32 * math.cos(math.radians(ring[0][1]))
            a = sum(x1 * k * y2 * 110.57 - x2 * k * y1 * 110.57 for (x1, y1), (x2, y2) in zip(ring, ring[1:]))
            total += abs(a / 2) * (1 if index == 0 else -1)
    return total


def farthest_km(geometry: dict, lat: float, lng: float) -> float:
    k = 111.32 * math.cos(math.radians(lat))
    return max(math.hypot((x - lng) * k, (y - lat) * 110.57)
               for polygon in geometry["coordinates"] for x, y in polygon[0])


def reachability(area: str, minutes: int, mode: str = "DRIVE", direction: str = "FROM",
                 tool_context=None) -> dict:
    """The area reachable from (FROM) or able to reach (TO) a place within a travel time."""
    mode, direction = mode.upper(), direction.upper()
    if mode not in MAX_MINUTES or direction not in ("FROM", "TO"):
        raise ValueError("mode must be DRIVE, TWO_WHEELER, WALK or BICYCLE; direction FROM or TO")
    if not 1 <= minutes <= MAX_MINUTES[mode]:
        raise ValueError(f"{mode} supports 1 to {MAX_MINUTES[mode]} minutes")
    lat, lng = resolve_area(area)
    cfg = settings()
    if cfg.demo:
        geometry, source = _demo_geometry(lat, lng, minutes, mode, direction), "synthetic_demo"
    else:
        import os

        key = os.getenv("GOOGLE_MAPS_API_KEY", "")
        if not key:
            raise ValueError("GOOGLE_MAPS_API_KEY is required for live isochrones")
        if not _guard.take("isochrones", 30, 4.0, 1):
            raise ValueError("Isochrones request budget used up; try again shortly")
        geometry, source = _fetch(request_body(lat, lng, minutes, mode, direction), key), "google_maps"
    reach, circle = area_km2(geometry), math.pi * farthest_km(geometry, lat, lng) ** 2
    add_layer(tool_context, "reach", [feature(
        geometry, label=f"{minutes} min {WORDS[mode]}", color="#8e6cf0", intensity=0.3,
        minutes=minutes, area_km2=round(reach, 1), circle_km2=round(circle, 1), source=source)])
    return {"status": "ok", "data_source": source, "area_km2": round(reach, 1), "circle_km2": round(circle, 1)}
