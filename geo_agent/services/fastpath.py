"""Answer common questions with one decision, one query and a template. No LLM generation."""
from ..config import settings
from ..tools import imagery, isochrones, network, places, roads
from ..tools.common import collect_layers

THRESHOLD = 0.85


class _Ctx:
    def __init__(self):
        self.state = {}


def plan(route: dict):
    """Return (kind, args) when the route is safe to answer directly, else None."""
    sure = lambda key: route[key][1] >= THRESHOLD and route[key][0] != "other"
    if route["complex"] >= 0.3 or not (sure("intent") and sure("area")):
        return None
    intent, area = route["intent"][0], route["area"][0]
    if intent == "places" and sure("place_type"):
        return "places", {"area": area, "place_type": route["place_type"][0]}
    if intent == "roads" and sure("metric"):
        return "roads", {"area": area, "metric": route["metric"][0]}
    if intent == "assets" and sure("asset_type"):
        return "assets", {"area": area, "asset_type": route["asset_type"][0]}
    return None


def cache_key(kind: str, args: dict) -> str:
    cfg = settings()
    source = "demo" if cfg.demo else f"live:{cfg.project}"
    return f"v2:{source}:{kind}:" + ":".join(f"{k}={args[k]}" for k in sorted(args))


PLANNERS = {"coverage": network.depot_coverage, "bands": network.time_bands,
            "scout": network.site_scout, "dispatch": network.plan_dispatch}


def _sentence(kind: str, args: dict, r: dict) -> str:
    title = lambda a: a.replace("_", " ").title()
    if kind == "coverage":
        gaps = f" Not covered: {', '.join(r['gaps'])}." if r["gaps"] else " No known area is left uncovered."
        return (f"Together {', '.join(map(title, args['depots']))} cover about {r['union_km2']} km2 within "
                f"{args['minutes']} minutes; {r['shared_km2']} km2 is covered by more than one.{gaps}")
    if kind == "bands":
        parts = ", ".join(f"{b['value']} km2 in {b['label']}" for b in r["bands"])
        return f"From {title(args['area'])} you can reach {parts}."
    if kind == "scout":
        best = r["ranking"][0]
        return (f"{title(best['area'])} scores highest for a new {args['place_type']}: {best['reach_km2']} km2 "
                f"walkable in 10 minutes and {best['competitors']} existing nearby. The score weighs those two "
                "equally; it does not include rent or footfall.")
    return (f"{r['served']} of {r['served'] + r['skipped']} sample stops are assigned to {r['vans_used']} vans. "
            "Lines show visiting order, not the road path.")


def run(kind: str, args: dict) -> dict:
    ctx = _Ctx()
    if kind in PLANNERS:
        r = PLANNERS[kind](tool_context=ctx, **args)
        text = _sentence(kind, args, r)
        if r["data_source"] == "synthetic_demo":
            text += " (Synthetic demo data.)"
        return {"answer": text, "layers": collect_layers(ctx.state), "path": "fast",
                "summary": {k: r[k] for k in ("stats", "title", "bars")}}
    where = args["area"].replace("_", " ").title()
    if kind == "places":
        r = places.places_density(tool_context=ctx, **args)
        top = r["top_cells"][0]["count"] if r["top_cells"] else 0
        text = (f"{r['total']} {args['place_type']} places across {r['cells']} cells around {where}. "
                f"The densest cell has {top}.")
    elif kind == "roads":
        r = roads.road_congestion(tool_context=ctx, **args)
        if r["worst"]:
            w = r["worst"][0]
            text = f"Worst corridor near {where} by {args['metric']} (peak hours): {w['name']}, {w[args['metric']]:.2f}."
        else:
            text = f"No monitored routes found near {where}."
    elif kind == "reach":
        r = isochrones.reachability(tool_context=ctx, **args)
        way = isochrones.WORDS[args["mode"]]
        subject = (f"can reach {where} within {args['minutes']} minutes {way}" if args["direction"] == "TO"
                   else f"is reachable from {where} within {args['minutes']} minutes {way}")
        text = (f"About {r['area_km2']} km2 {subject}. A plain circle out to the farthest point "
                f"would claim {r['circle_km2']} km2.")
    else:
        r = imagery.find_assets(tool_context=ctx, **args)
        text = f"Found {r['count']} {args['asset_type'].replace('_', ' ')} observations near {where}."
    if r["data_source"] == "synthetic_demo":
        text += " (Synthetic demo data.)"
    return {"answer": text, "layers": collect_layers(ctx.state), "path": "fast"}
