"""Single source of truth for eval cases. Run to regenerate geo.evalset.json."""
import json
from pathlib import Path

CASES = [
    ("places_density", "Where are restaurants densest in central London?",
     "places_agent", "search_places_knowledge", "places_density"),
    ("places_cafes", "Show cafe density around Shoreditch on a map.",
     "places_agent", "search_places_knowledge", "places_density"),
    ("roads_bottleneck", "What are the worst bottlenecks near Westminster at peak hours?",
     "roads_agent", "search_roads_knowledge", "road_congestion"),
    ("roads_reliability", "Which roads near Canary Wharf are the most unpredictable?",
     "roads_agent", "search_roads_knowledge", "road_congestion"),
    ("imagery_signs", "Audit 3 road signs for legibility in central London.",
     "imagery_agent", "search_imagery_knowledge", "find_assets", "inspect_asset"),
    ("imagery_poles", "Check 2 utility poles in San Francisco for leaning.",
     "imagery_agent", "search_imagery_knowledge", "find_assets", "inspect_asset"),
]
# Planning tools draw their own layers, so no knowledge search or render_map step is expected.
PLANNING = [
    ("depot_coverage", "Which areas can Shoreditch and Canary Wharf cover within 20 minutes by bike?", "depot_coverage"),
    ("site_scout", "Where should I open a cafe: Shoreditch or Westminster?", "site_scout"),
    ("dispatch", "Plan deliveries with 3 vans from Shoreditch to 12 stops.", "plan_dispatch"),
]


def build() -> dict:
    cases = []
    for eval_id, prompt, agent, *tools in CASES:
        uses = [{"name": "transfer_to_agent", "args": {"agent_name": agent}}]
        uses += [{"name": t, "args": {}} for t in [*tools, "render_map"]]
        cases.append({"eval_id": eval_id, "conversation": [{
            "invocation_id": eval_id,
            "user_content": {"role": "user", "parts": [{"text": prompt}]},
            "intermediate_data": {"tool_uses": uses},
        }]})
    for eval_id, prompt, tool in PLANNING:
        cases.append({"eval_id": eval_id, "conversation": [{
            "invocation_id": eval_id,
            "user_content": {"role": "user", "parts": [{"text": prompt}]},
            "intermediate_data": {"tool_uses": [
                {"name": "transfer_to_agent", "args": {"agent_name": "reach_agent"}}, {"name": tool, "args": {}}]},
        }]})
    return {"eval_set_id": "geo_agent_core", "eval_cases": cases}


if __name__ == "__main__":
    Path(__file__).with_name("geo.evalset.json").write_text(json.dumps(build(), indent=2) + "\n")
