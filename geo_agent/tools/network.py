"""Planning over several places: multi-depot coverage, travel-time bands, Site Scout and dispatch."""
import json
import math
import os
import re
from datetime import datetime, timedelta, timezone

from ..config import settings
from . import isochrones, places
from .common import AREAS, add_layer, feature, resolve_area

COLORS = ["#8e6cf0", "#1a73e8", "#34a853", "#f9ab00", "#d93025", "#12b5cb"]
PLACE_TYPES = ("restaurant", "cafe", "pharmacy")
GRID = 90
ROUTES_URL = "https://routeoptimization.googleapis.com/v1/projects/{}:optimizeTours"


def _title(area: str) -> str:
    return area.replace("_", " ").title()


class _Scratch:
    """Collects a sub-tool's layer so this module can restyle it."""

    def __init__(self):
        self.state = {}


def _reach(area, minutes, mode, direction):
    scratch = _Scratch()
    result = isochrones.reachability(area, minutes, mode, direction, tool_context=scratch)
    return result, scratch.state["layer_reach"][0]["geometry"]


def _inside(lng, lat, geometry) -> bool:
    for polygon in geometry["coordinates"]:
        hit = False
        for ring in polygon:  # even-odd rule, so holes are excluded
            for (x1, y1), (x2, y2) in zip(ring, ring[1:]):
                if (y1 > lat) != (y2 > lat) and lng < (x2 - x1) * (lat - y1) / (y2 - y1) + x1:
                    hit = not hit
        if hit:
            return True
    return False


def overlap(geometries: list) -> dict:
    """Grid estimate of the union, the part two or more cover, and each one's exclusive part (km2)."""
    points = [p for g in geometries for poly in g["coordinates"] for p in poly[0]]
    west, east = min(p[0] for p in points), max(p[0] for p in points)
    south, north = min(p[1] for p in points), max(p[1] for p in points)
    dx, dy = (east - west) / GRID, (north - south) / GRID
    cell = dx * 111.32 * math.cos(math.radians((south + north) / 2)) * dy * 110.57
    union = shared = 0
    only = [0] * len(geometries)
    for i in range(GRID):
        for j in range(GRID):
            lng, lat = west + (i + 0.5) * dx, south + (j + 0.5) * dy
            owners = [n for n, g in enumerate(geometries) if _inside(lng, lat, g)]
            union += bool(owners)
            shared += len(owners) > 1
            if len(owners) == 1:
                only[owners[0]] += 1
    return {"union_km2": round(union * cell, 1), "shared_km2": round(shared * cell, 1),
            "exclusive_km2": [round(n * cell, 1) for n in only]}


def depot_coverage(depots: list[str], minutes: int, mode: str = "DRIVE", direction: str = "FROM",
                   tool_context=None) -> dict:
    """Combined reach of 2 to 6 depots: union, overlap, what only each depot covers, and gaps."""
    depots = list(dict.fromkeys(depots))
    if not 2 <= len(depots) <= 6:
        raise ValueError("Give 2 to 6 different depots")
    mode = mode.upper()
    results = [_reach(d, minutes, mode, direction.upper()) for d in depots]
    geometries = [g for _, g in results]
    stats = overlap(geometries)
    source = results[0][0]["data_source"]
    add_layer(tool_context, "reach", [
        feature(g, label=_title(d), color=COLORS[i], intensity=0.15, source=source)
        for i, (d, g) in enumerate(zip(depots, geometries))])
    # Gaps: known areas in the same city as a depot that no depot reaches.
    near = [a for a, (lat, lng) in AREAS.items() if a not in depots
            and any(abs(lat - AREAS[d][0]) < 0.3 and abs(lng - AREAS[d][1]) < 0.3 for d in depots)]
    gaps = [_title(a) for a in near if not any(_inside(AREAS[a][1], AREAS[a][0], g) for g in geometries)]
    return {"status": "ok", "data_source": source, **stats, "gaps": gaps,
            "stats": [("Covered km2", stats["union_km2"]), ("Shared km2", stats["shared_km2"]),
                      ("Gap areas", len(gaps))],
            "title": "Covered by one depot only (km2)",
            "bars": [{"label": _title(d), "value": v, "color": COLORS[i]}
                     for i, (d, v) in enumerate(zip(depots, stats["exclusive_km2"]))]}


def time_bands(area: str, minutes: list[int], mode: str = "WALK", tool_context=None) -> dict:
    """Nested reach areas for several travel times from one place."""
    minutes = sorted(set(minutes), reverse=True)
    if not 2 <= len(minutes) <= 4:
        raise ValueError("Give 2 to 4 different travel times")
    results = [_reach(area, m, mode.upper(), "FROM") for m in minutes]
    source = results[0][0]["data_source"]
    add_layer(tool_context, "reach", [
        feature(g, label=f"{m} min", color=COLORS[i], intensity=0.12, source=source)
        for i, (m, (_, g)) in enumerate(zip(minutes, results))])
    bars = [{"label": f"{m} min", "value": r["area_km2"], "color": COLORS[i]}
            for i, (m, (r, _)) in enumerate(zip(minutes, results))][::-1]
    return {"status": "ok", "data_source": source, "bands": bars, "stats": [],
            "title": "Reachable area (km2)", "bars": bars}


def site_scout(candidates: list[str], place_type: str = "cafe", minutes: int = 10, tool_context=None) -> dict:
    """Rank candidate areas: more walkable area is better, more existing places of the type is worse."""
    if place_type not in PLACE_TYPES:
        raise ValueError(f"place_type must be one of {PLACE_TYPES}")
    candidates = list(dict.fromkeys(candidates))
    if not 2 <= len(candidates) <= 6:
        raise ValueError("Give 2 to 6 candidate areas")
    rows = []
    for area in candidates:
        reach, geometry = _reach(area, minutes, "WALK", "FROM")
        # Aggregate count by radius; Places points are not joined against the isochrone.
        count = places.places_density(area, place_type)["total"]
        rows.append({"area": area, "reach_km2": reach["area_km2"], "competitors": count,
                     "geometry": geometry, "source": reach["data_source"]})
    top_reach = max(r["reach_km2"] for r in rows) or 1
    top_count = max(r["competitors"] for r in rows) or 1
    for r in rows:
        r["score"] = round(50 * r["reach_km2"] / top_reach + 50 * (1 - r["competitors"] / top_count))
    rows.sort(key=lambda r: -r["score"])
    add_layer(tool_context, "reach", [
        feature(r.pop("geometry"), label=f"{_title(r['area'])}: {r['score']}", color=COLORS[i],
                intensity=0.3 if i == 0 else 0.1, source=r["source"]) for i, r in enumerate(rows)])
    return {"status": "ok", "data_source": rows[0]["source"], "ranking": rows,
            "stats": [("Best score", rows[0]["score"]), ("Competitors there", rows[0]["competitors"])],
            "title": "Site score (0-100)",
            "bars": [{"label": _title(r["area"]), "value": r["score"], "color": COLORS[i]}
                     for i, r in enumerate(rows)]}


def sample_stops(depots: list, count: int) -> list:
    """Repeatable sample delivery points around the depots. Not real customers."""
    stops = []
    for i in range(count):
        lat, lng = resolve_area(depots[i % len(depots)])
        angle, km = i * 2.39996, 0.5 + (i * 7 % 11) * 0.18
        stops.append((round(lat + km * math.cos(angle) / 110.57, 6),
                      round(lng + km * math.sin(angle) / (111.32 * math.cos(math.radians(lat))), 6)))
    return stops


def _km(a, b):
    return math.hypot((a[1] - b[1]) * 111.32 * math.cos(math.radians(a[0])), (a[0] - b[0]) * 110.57)


def tours_request(starts: list, stops: list, capacity: int, hours: int, start: datetime) -> dict:
    point = lambda p: {"latitude": p[0], "longitude": p[1]}
    stamp = lambda t: t.strftime("%Y-%m-%dT%H:%M:%SZ")
    return {"model": {
        "globalStartTime": stamp(start), "globalEndTime": stamp(start + timedelta(hours=hours)),
        "shipments": [{"label": f"stop-{i + 1}", "penaltyCost": 1000,
                       "loadDemands": {"parcels": {"amount": "1"}},
                       "deliveries": [{"arrivalLocation": point(p), "duration": "300s"}]}
                      for i, p in enumerate(stops)],
        "vehicles": [{"label": f"van-{i + 1}", "startLocation": point(s), "endLocation": point(s),
                      "loadLimits": {"parcels": {"maxLoad": str(capacity)}},
                      "costPerHour": 30, "costPerKilometer": 1} for i, s in enumerate(starts)]}}


def demo_solve(starts: list, stops: list, capacity: int, hours: int) -> dict:
    """Greedy nearest-stop stand-in for the optimiser, in the same response shape."""
    left, routes = set(range(len(stops))), []
    for v, depot in enumerate(starts):
        at, used, visits, km = depot, 0.0, [], 0.0
        while left and len(visits) < capacity:
            i = min(left, key=lambda s: (_km(at, stops[s]), s))
            leg, home = _km(at, stops[i]), _km(stops[i], depot)
            if used + leg / 20 + 1 / 12 + home / 20 > hours:
                break
            used, km, at = used + leg / 20 + 1 / 12, km + leg, stops[i]
            visits.append({"shipmentIndex": i})
            left.remove(i)
        if visits:
            routes.append({"vehicleIndex": v, "visits": visits,
                           "metrics": {"travelDistanceMeters": round((km + _km(at, depot)) * 1000)}})
    return {"routes": routes, "skippedShipments": [{"index": i} for i in sorted(left)]}


def _call_routes(body: dict) -> dict:
    import google.auth
    from google.auth.transport.requests import AuthorizedSession

    # OAuth only; API keys are not accepted by this API.
    credentials, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
    response = AuthorizedSession(credentials).post(ROUTES_URL.format(settings().project), json=body, timeout=60)
    response.raise_for_status()
    return response.json()


def plan_dispatch(depots: list[str], vehicles: int = 3, stops: int = 12, capacity: int = 6,
                  hours: int = 4, tool_context=None, delivery_points: list[list[float]] | None = None) -> dict:
    """Live dispatch requires explicit latitude/longitude pairs for every stop."""
    depots = list(dict.fromkeys(depots))
    if not (1 <= len(depots) <= 6 and 1 <= vehicles <= 10 and 1 <= stops <= 50 and capacity >= 1 and 1 <= hours <= 12):
        raise ValueError("Limits: 1-6 depots, 1-10 vans, 1-50 stops, shift of 1-12 hours")
    starts = [resolve_area(depots[i % len(depots)]) for i in range(vehicles)]
    if delivery_points is not None:
        if len(delivery_points) != stops or any(len(p) != 2 or not (
                -90 <= p[0] <= 90 and -180 <= p[1] <= 180) for p in delivery_points):
            raise ValueError("Provide one valid latitude/longitude pair per stop")
        points = delivery_points
    elif settings().demo:
        points = sample_stops(depots, stops)
    else:
        raise ValueError("Sample delivery points are disabled in live mode")
    if settings().demo:
        reply, source = demo_solve(starts, points, capacity, hours), "synthetic_demo"
    else:
        tomorrow = datetime.now(timezone.utc).replace(hour=9, minute=0, second=0) + timedelta(days=1)
        reply = _call_routes(tours_request(starts, points, capacity, hours, tomorrow))
        source = "google_maps"
    features, bars = [], []
    for route in reply.get("routes", []):
        v = route.get("vehicleIndex", 0)  # protobuf JSON omits zero values
        order = [x.get("shipmentIndex", 0) for x in route.get("visits", [])]
        if not order:
            continue
        path = [starts[v], *[points[i] for i in order], starts[v]]
        color = COLORS[v % len(COLORS)]
        # Straight lines show the visiting order; they are not the road path.
        features.append(feature({"type": "LineString", "coordinates": [[p[1], p[0]] for p in path]},
                                label=f"Van {v + 1}", color=color, source=source))
        features += [feature({"type": "Point", "coordinates": [points[i][1], points[i][0]]},
                             label=f"Van {v + 1}, stop {n}", color=color, source=source)
                     for n, i in enumerate(order, 1)]
        km = round(route.get("metrics", {}).get("travelDistanceMeters", 0) / 1000, 1)
        bars.append({"label": f"Van {v + 1}: {len(order)} stops, {km} km", "value": len(order), "color": color})
    skipped = len(reply.get("skippedShipments", []))
    add_layer(tool_context, "dispatch", features)
    return {"status": "ok", "data_source": source, "served": stops - skipped, "skipped": skipped,
            "vans_used": len(bars),
            "stats": [("Stops served", stops - skipped), ("Skipped", skipped), ("Vans used", len(bars))],
            "title": "Stops per van", "bars": bars}


def parse_question(text: str):
    """Map planning wording to (kind, args), else None. Numbers are read exactly."""
    t = text.lower()
    found = sorted((t.find(a.replace("_", " ")), a) for a in AREAS if a.replace("_", " ") in t)
    areas = [a for _, a in found]
    mode = ("WALK" if re.search(r"\bwalk|on foot", t) else
            "BICYCLE" if re.search(r"\bcycl|\bbike|bicycl", t) else "DRIVE")
    group = re.search(r"((?:\d{1,3}\s*(?:,|and|&)?\s*)+)[\s-]*min", t)
    minutes = [int(n) for n in re.findall(r"\d+", group.group(1))] if group else []
    limit = isochrones.MAX_MINUTES[mode]
    if any(not 1 <= m <= limit for m in minutes):
        return None

    def number(word, default):
        match = re.search(r"(\d+)\s*" + word, t)
        return int(match.group(1)) if match else default

    if areas and re.search(r"deliver|dispatch|\bvans?\b|route optimi", t):
        args = {"depots": areas, "vehicles": number("van", 3), "stops": number("(?:stop|deliver|parcel)", 12)}
        return ("dispatch", args) if 1 <= args["vehicles"] <= 10 and 1 <= args["stops"] <= 50 else None
    types = [p for p in PLACE_TYPES if p in t or (p == "pharmacy" and "pharmacies" in t)]
    if re.search(r"where should|best (site|location|place)|open a|site scout", t) and len(types) == 1:
        chosen = areas if len(areas) > 1 else ["shoreditch", "westminster", "canary_wharf", "central_london"]
        return "scout", {"candidates": chosen[:6], "place_type": types[0]}
    if len(areas) == 1 and 2 <= len(set(minutes)) <= 4:
        return "bands", {"area": areas[0], "minutes": minutes, "mode": mode}
    if 2 <= len(areas) <= 6 and len(minutes) == 1 and re.search(r"cover|depot|reach|gap|overlap", t):
        direction = "TO" if re.search(r"who can reach|inbound|return", t) else "FROM"
        return "coverage", {"depots": areas, "minutes": minutes[0], "mode": mode, "direction": direction}
    return None


def calls(kind: str, args: dict) -> int:
    """Maps API requests a plan will make, for quota accounting."""
    key = {"coverage": "depots", "bands": "minutes", "scout": "candidates"}.get(kind)
    return len(set(args[key])) if key else 1
