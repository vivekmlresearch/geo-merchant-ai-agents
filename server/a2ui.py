"""Turn an orchestrator result into an A2UI 1.0 surface (declarative UI, no code)."""
import json
import os
from pathlib import Path

CATALOG = json.loads((Path(__file__).parent / "catalog" / "geo_catalog.json").read_text())
CATALOG_ID = CATALOG["catalogId"]

SUGGESTIONS = [
    "Where are cafes densest in shoreditch?",
    "Worst traffic bottlenecks in westminster?",
    "Find utility pole observations in san francisco",
    "What is reachable within 15 minutes walking from shoreditch?",
    "Which areas can shoreditch and canary wharf cover within 20 minutes by bike?",
    "Compare 5, 10 and 15 minute walks from shoreditch",
    "Where should I open a cafe: shoreditch, westminster or canary wharf?",
    "Plan deliveries with 3 vans from shoreditch and canary wharf to 14 stops",
]

PATHS = {"lookup": "Google Maps search", "fast": "Direct data lookup", "cache": "Saved answer", "agent": "AI agents"}


def _summary(layers: dict):
    """Headline numbers and a ranked list, read from the map features themselves."""
    stats, title, bars = [], "", []
    if places := layers.get("places"):
        counts = sorted((f["properties"].get("count", 0) for f in places), reverse=True)
        stats += [("Places", sum(counts)), ("Map cells", len(counts))]
        title = "Busiest cells"
        bars = [{"label": f"Cell {i}", "value": n} for i, n in enumerate(counts[:5], 1)]
    if roads := layers.get("roads"):
        props = [f["properties"] for f in roads if "value" in f["properties"]]
        stats.append(("Corridors", len(roads)))
        if props:
            top = sorted(props, key=lambda p: -p["value"])[:5]
            stats.append((f"Worst {top[0]['metric']}", top[0]["value"]))
            title = "Worst corridors"
            bars = [{"label": p["name"], "value": p["value"], "color": p.get("color")} for p in top]
    if imagery := layers.get("imagery"):
        stats.append(("Street assets", len(imagery)))
    if (reach := layers.get("reach")) and "circle_km2" in reach[0]["properties"]:
        p = reach[0]["properties"]
        stats += [("Minutes", p["minutes"]), ("Reachable km2", p["area_km2"]), ("Circle km2", p["circle_km2"])]
    return stats, title, bars


def surface(surface_id: str, result: dict, steps: list) -> list:
    layers = result.get("layers") or {}
    summary = result.get("summary")
    stats, title, bars = ((summary["stats"], summary["title"], summary["bars"]) if summary
                          else _summary(layers))
    data = {"answer": result.get("answer") or "No answer was produced.", "steps": steps}
    components, main = [], []

    def add(cid, component, parent=None, **props):
        components.append({"id": cid, "component": component, **props})
        if parent is not None:
            parent.append(cid)

    add("badge", "Text", main, text=PATHS.get(result.get("path"), "Answer"), variant="caption")
    add("answer", "Text", main, text={"@path": "/answer"}, variant="body")
    if result.get("warning"):
        add("warning", "Text", main, text=result["warning"], variant="caption")
    if stats:
        row = []
        for i, (label, value) in enumerate(stats):
            data.setdefault("stats", {})[f"s{i}"] = value
            add(f"stat{i}", "StatTile", row, label=label, value={"@path": f"/stats/s{i}"})
        add("stats", "Row", main, children=row)
    if layers:
        data["layers"] = layers
        add("map", "GeoMap", main, layers={"@path": "/layers"})
    if any(f["properties"].get("source") == "google_maps" for f in [*layers.get("reach", []), *layers.get("dispatch", [])]):
        add("attribution", "Text", main, text="Google Maps", variant="caption")
    if bars:
        data["bars"] = bars
        add("bars", "BarList", main, title=title, items={"@path": "/bars"})
    add("trace", "TraceList", main, steps={"@path": "/steps"})
    chips = []
    suggestions = SUGGESTIONS if os.getenv("GEO_AGENT_DEMO", "1") == "1" else SUGGESTIONS[:-1]
    if result.get("agents"):
        suggestions = ["business: Compare pricing and stock", "business: Evaluate delivery risk"]
    if result.get("path") == "lookup":
        suggestions = []
    for i, question in enumerate(suggestions):
        add(f"next{i}label", "Text", text=question)
        add(f"next{i}", "Button", chips, child=f"next{i}label",
            action={"event": {"name": "ask", "context": {"question": question}}})
    add("next", "Row", main, children=chips)
    add("root", "Column", children=main)
    return [{"version": "1.0", "createSurface": {
        "surfaceId": surface_id, "catalogId": CATALOG_ID,
        "components": components, "dataModel": data}}]
