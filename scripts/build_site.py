"""Build the public website: the Merchant AI pages, running on sample data recorded from the real app.

    python scripts/build_site.py OUT_DIR

GitHub Pages cannot run the Python server. This script fills a temporary workspace with a sample business, runs
the real agents on it, saves their results as demo-data.json, and copies the pages with site/demo.js in place of
the server. The saved workspace and geo_agent/.env are never read. Publish OUT_DIR as the gh-pages branch.
"""
import asyncio
import io
import json
import os
import re
import shutil
import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "server/static"
BASE = "/geo-merchant-ai-agents"
sys.path.insert(0, str(ROOT))

SITES = [("Harbour Coffee Shoreditch", "Shoreditch", "London", 51.5265, -0.0805, 42, 42, 15, "7-19", True),
         ("Harbour Coffee Ancoats", "Ancoats, Manchester", "North", 53.4847, -2.2269, 9, 14, 12, "7-18", True),
         ("Harbour Coffee Canton", "Canton, Cardiff", "Wales", 51.4826, -3.2037, 31, 31, 12, "", True),
         ("Harbour Coffee Leith", "Leith, Edinburgh", "Scotland", 55.9758, -3.1707, 26, 26, 10, "8-18", True),
         ("Harbour Coffee Ouseburn", "Ouseburn, Newcastle", "North", 54.9738, -1.6132, 5, 8, 10, "8-17", False)]
CHAT = "How can I improve customer retention?"
# Question, agent, then the tool calls the model would make. The tools really run, on synthetic data.
GEO = {
    "Where are restaurants densest in central London?": ("places_agent", [
        ("load_skill", dict(skill_name="bigquery-geospatial")),
        ("search_places_knowledge", dict(query="restaurant density")),
        ("places_density", dict(area="central_london", place_type="restaurant")),
        ("render_map", dict(title="Restaurants in central London"))],
        "The map shows restaurant counts per hexagon in central London. Darker cells have more restaurants."),
    "What are the worst bottlenecks near Westminster?": ("roads_agent", [
        ("load_skill", dict(skill_name="rmi-traffic-metrics-grounding")),
        ("search_roads_knowledge", dict(query="travel time index")),
        ("road_congestion", dict(area="westminster")),
        ("render_map", dict(title="Westminster bottlenecks"))],
        "The map ranks roads near Westminster by travel time index. Red roads are the slowest compared with free flow."),
    "Find 5 utility poles in San Francisco.": ("imagery_agent", [
        ("load_skill", dict(skill_name="analyze-utility-pole")),
        ("search_imagery_knowledge", dict(query="utility pole audit")),
        ("find_assets", dict(area="san_francisco", asset_type="utility_pole", limit=5)),
        ("render_map", dict(title="Utility poles in San Francisco"))],
        "Five utility pole observations near San Francisco are on the map."),
    "Which areas can Shoreditch reach in 20 minutes by bike?": ("reach_agent", [
        ("load_skill", dict(skill_name="isochrone-reachability")),
        ("reachability", dict(area="shoreditch", minutes=20, mode="BICYCLE")),
        ("render_map", dict(title="20 minutes by bike from Shoreditch"))],
        "The shaded area is reachable from Shoreditch within 20 minutes by bike.")}
# Wording that is only true when a server is running next to the page.
WORDING = {
    "home.js": [("'Local workspace'", "'Sample workspace'")],
    "lab.js": [("'Local only · external APIs off'", "'Sample workspace'"),
               ("Reconnect to the local server for specialist review and approval.",
                "Run the app on your own computer for specialist review and approval."),
               ("'Offline arithmetic'", "'Calculated in your browser'"),
               ("uncertainty requires the local JAX server", "uncertainty needs the app on your own computer")],
    "merchant.js": [("Local workspace · shared on this computer · billing disabled",
                     "Sample workspace · edits stay in this tab · billing disabled")],
    "hub.js": [("New scenarios every 15 seconds while the local server runs. Controls apply to future cycles until restart. "
                "Execute always reviews your saved workspace.",
                "This page replays recorded cycles, a new one every 15 seconds. Controls apply from the next cycle."),
               ("Continuous scenarios are available only on the local server. Start scripts/local.py.",
                "Run the app on your own computer to schedule reviews.")],
    "flow.js": [("Merchant team runs on this computer with rules. No model is called.",
                 "Merchant team answers any business question with its written rules. No model is called."),
                ("Geo agents are running. Questions call Gemini with the settings in geo_agent/.env and may cost money.",
                 "Pick a question below to replay it. The tools ran on synthetic data. Model choices are scripted."),
                ("Geo agents (Gemini)", "Geo agents (recorded replay)"),
                ("consoleLink.hidden=app!=='geo'||!info.ready", "consoleLink.hidden=true")],
}


def ok(response):
    assert response.status_code == 200, f"{response.request.url}: {response.status_code} {response.text[:300]}"
    return response.json()


def rows(response):
    return [json.loads(line[5:]) for line in response.text.splitlines() if line.startswith("data:")]


async def simulate():
    from server import review, simulation
    lab, cycles = simulation.Lab(), []
    for lab.cycle in range(1, 11):
        await asyncio.gather(*(lab.run(i, review.ORDER) for i in range(len(simulation.STORES))))
        cycles.append([dict(run=run, actions=simulation.actions(run)) for run in list(lab.history)[:3]])
    assert not lab.errors
    return cycles


def specialist_notes():
    """What each specialist says about the sample workspace, in the words commerce.Specialist uses."""
    from geo_agent import commerce, trace
    from server import twin
    token = trace.begin("Website")
    try:
        facts = twin.context("local:127.0.0.1")
    finally:
        trace.current.reset(token)
    return {k: f"{r['name']} · {facts.get(k, 'More evidence may be needed.')} {commerce.guidance(k)}"
            for k, r in commerce.ROLES.items()}


async def geo_runs():
    """Run the real geo agents and tools. Only the model's choices are scripted."""
    from google.adk.models import BaseLlm, LlmResponse
    from google.adk.runners import InMemoryRunner
    from google.genai import types
    from geo_agent.agent import root_agent
    from server import flow

    class Scripted(BaseLlm):
        agent: str
        plan: list
        answer: str

        async def generate_content_async(self, request, stream=False):
            done = sum(1 for c in request.contents for p in c.parts or []
                       if p.function_response and p.function_response.name != "transfer_to_agent")
            if self.agent and self.agent.removesuffix("_agent") and "transfer" in self.model:
                call = ("transfer_to_agent", dict(agent_name=self.agent))
            else:
                call = self.plan[done] if done < len(self.plan) else None
            part = (types.Part(function_call=types.FunctionCall(name=call[0], args=call[1])) if call
                    else types.Part(text=self.answer))
            yield LlmResponse(content=types.Content(role="model", parts=[part]))

    result, agents = {}, [root_agent, *root_agent.sub_agents]
    models = [a.model for a in agents]
    try:
        for question, (agent, plan, answer) in GEO.items():
            for a in agents:
                a.model = Scripted(model="transfer" if a is root_agent else "work", agent=agent, plan=plan,
                                   answer=answer + " (Synthetic data.)")
            runner = InMemoryRunner(agent=root_agent, app_name="site")
            session = await runner.session_service.create_session(app_name="site", user_id="site")
            message = types.Content(role="user", parts=[types.Part(text=question)])
            found = []
            async for event in runner.run_async(user_id="site", session_id=session.id, new_message=message):
                found += flow.steps(event.model_dump(mode="json", by_alias=True, exclude_none=True))
            await runner.close()
            bad = [r for r in found if r["type"] == "error" or r.get("ok") is False]
            assert not bad and found[-1]["type"] in ("text", "state"), (question, bad)
            for row in found:
                row.pop("at", None)
            result[question] = found
    finally:
        for a, model in zip(agents, models):
            a.model = model
    return result


def record(work):
    os.environ.update(MV_LOCAL_ONLY="1", MV_BATCH="0", GEO_AGENT_DEMO="1", AUTH_MODE="none", REQUIRE_SUBSCRIPTION="0",
                      REQUESTS_PER_MINUTE="1000", OTEL_TO_CLOUD="0", USE_DECISIONS="0", APP_CHECK="0",
                      MERCHANT_DATABASE="", REDIS_URL="", AGENT_ENGINE_ID="", MEMORY_BANK="0", GEO_MCP="",
                      MV_ALLOW_GEMINI="0", MV_GEMMA_MODEL="", GOOGLE_MAPS_API_KEY="", GOOGLE_PLACES_SERVER_KEY="",
                      GOOGLE_CLOUD_PROJECT="", GEO_ADK_PORT="1", MERCHANT_DB_PATH=str(work / "sample.sqlite"))
    from fastapi.testclient import TestClient
    from geo_agent import commerce
    from server import app as server, merchant, review
    today, local = date.today(), {"x-mv-control": "local"}
    d = {"order": review.ORDER, "aliases": commerce.ALIASES}
    d["cycles"] = asyncio.run(simulate())
    with TestClient(server.app, base_url="http://localhost", client=("127.0.0.1", 9000)) as c:
        ok(c.put("/v1/merchant/profile", json=dict(name="Harbour Coffee", category="Coffee shop", area="Shoreditch, London",
                                                   phone="+44 20 7946 0000", website="https://example.com", hours="")))
        for i in range(21, 0, -1):
            day, busy = today - timedelta(days=i), (today - timedelta(days=i)).weekday() >= 4
            ok(c.put("/v1/merchant/metrics", json=dict(day=str(day), views=180 + 60 * busy + i * 7 % 23, calls=9 + i % 5,
                                                       visits=64 + 25 * busy + i * 5 % 11, units=38 + 14 * busy + i * 3 % 9)))
        ok(c.post("/v1/merchant/catalog-summary", json=dict(checked=48, title=1, price=2, availability=3, issues=5)))
        version = 0
        for i, (name, area, region, lat, lng, stock, online, threshold, hours, web) in enumerate(SITES):
            version = ok(c.post("/v1/portfolio", json=dict(version=version, item=dict(
                id=f"{i + 1:032x}", name=name, area=area, region=region, lat=lat, lng=lng, sku="House blend 250 g",
                stock=stock, online=online, threshold=threshold, hours=hours,
                website="https://example.com" if web else ""))))["version"]
        for i, (site, channel, spend, revenue, clicks, visits) in enumerate([
                (1, "Local inventory ads", 60, 214, 131, 22), (2, "Maps ads", 45, 38, 74, 9),
                (1, "Performance Max", 80, 256, 190, 31), (3, "Maps ads", 40, 122, 66, 14)]):
            version = ok(c.post("/v1/portfolio", json=dict(version=version, item=dict(
                site=f"{site:032x}", channel=channel, day=str(today - timedelta(days=i + 1)), currency="GBP",
                spend=spend, revenue=revenue, clicks=clicks, visits=visits))))["version"]
        plan = ok(c.post("/v1/twin/plan", json=dict(question="Should I raise the price of the house blend?", price=850,
                                                    cost=390, fixed=12000, demand=300, stock=340, budget=140000,
                                                    proposed=895, expected=290, capacity=60, rival=920)))
        ok(c.post("/v1/twin/approve/" + plan["id"], json={}))
        d["ideas"] = ok(c.post("/v1/merchant/ideas"))
        chat = rows(c.post("/v1/agui", json=dict(threadId="THREAD_ID", runId="RUN_ID", messages=[
            dict(id="1", role="user", content=CHAT)])))
        assert chat[-1]["type"] == "RUN_FINISHED", chat[-1]
        for _ in range(2):
            stream = c.post("/v1/execute")
            finish = json.loads(stream.text.splitlines()[-1])["run"]
            assert finish["status"] == "completed", finish["status"]
        d["execute"], d["chat"] = finish, chat
        d["notes"] = specialist_notes()
        # The browser builds its own answers from these notes, so check they match what the app says.
        said = next(e["delta"] for e in chat if e["type"] == "TEXT_MESSAGE_CONTENT")
        assert all(d["notes"][k] in said for k in commerce.select(CHAT)), said
        team = rows(c.post("/v1/flow/ask", headers=local, json=dict(app="team", text=CHAT)))
        assert [r["text"] for r in team if r["type"] == "text"] == [d["notes"][k] for k in commerce.select(CHAT)]
        for cycles in (d["cycles"][:5], d["cycles"]):
            server.app.state.lab.history.clear()
            server.app.state.lab.history.extend(x["run"] for cycle in cycles for x in cycle)
            ok(c.post("/v1/evaluations"))
        for key, path in dict(config="/config", specialists="/v1/specialists", map="/v1/agent-map", explain="/v1/explain",
                              portfolio="/v1/portfolio", merchant="/v1/merchant", twin="/v1/twin",
                              evaluations="/v1/evaluations", flow="/v1/flow").items():
            d[key] = ok(c.get(path))
        # Saving each sample day is setup, not something an agent did.
        d["traces"] = [t for t in ok(c.get("/v1/traces")) if t["kind"] != "Portfolio update"]
        d["flow"].update(ready=True, starting=False, failed=False, console="")
    merchant.local_db().close()
    merchant._local_db.cache_clear()
    d["geo"] = asyncio.run(geo_runs())
    text = json.dumps(d, separators=(",", ":"), ensure_ascii=False)
    for private in (str(Path.home()), str(ROOT), Path.home().name + "@"):
        assert private not in text and private.replace("\\", "\\\\") not in text, "Personal path in the recording"
    return text


def font(out):
    """Cut the 3.8 MB font to the characters and axes the pages use, if fontTools and brotli are installed."""
    try:
        import brotli  # noqa: F401
        from fontTools import subset
        from fontTools.ttLib import TTFont
        from fontTools.varLib import instancer
    except ImportError:
        print("Kept the full-size font. Install fonttools and brotli for a faster website.")
        return
    small, cut = TTFont(out / "merchant.ttf"), subset.Subsetter(subset.Options(layout_features=["*"]))
    cut.populate(unicodes=[*range(0x20, 0x250), *range(0x2000, 0x2300), *range(0x25A0, 0x2600), 0xFF0B])
    cut.subset(small)
    buffer = io.BytesIO()
    small.save(buffer)
    small = instancer.instantiateVariableFont(TTFont(buffer), dict(wdth=None, ROND=None, slnt=None))
    small.flavor = "woff2"
    small.save(out / "merchant.woff2")
    (out / "merchant.ttf").unlink()
    css = out / "expressive.css"
    old = f'url({BASE}/merchant.ttf) format("truetype")'
    text = css.read_text(encoding="utf-8")
    assert old in text
    css.write_text(text.replace(old, f'url({BASE}/merchant.woff2) format("woff2")'), encoding="utf-8", newline="\n")


def pages(out):
    names = [p.relative_to(STATIC).as_posix() for p in STATIC.rglob("*") if p.is_file()]
    names = [n for n in names if not n.startswith("ng/") and n != "sw.js"]
    files = "|".join(re.escape(n) for n in names)
    absolute = re.compile(rf"""(?<=["'(])/(?=(?:{files})\b|["']\)?[,>\s;]|\?site=)""")
    for name in names:
        source, target = STATIC / name, out / name
        target.parent.mkdir(parents=True, exist_ok=True)
        if source.suffix not in (".html", ".js", ".css", ".webmanifest") or name in ("material.js", "js/core/protocol.js"):
            shutil.copyfile(source, target)
            continue
        text = source.read_text(encoding="utf-8-sig")
        for old, new in WORDING.get(name, []):
            assert old in text, f"{name} no longer contains: {old}"
            text = text.replace(old, new)
        text = absolute.sub(BASE + "/", text).replace("'serviceWorker' in navigator", "false")
        if source.suffix == ".html":
            head = (f'<link rel="icon" href="{BASE}/icon-192.png"><link rel="stylesheet" href="{BASE}/demo.css">'
                    f'<script src="{BASE}/demo.js"></script>')
            if name == "index.html":
                about = "AI agents for local merchants and maps. Watch every agent, tool call and handoff."
                head += (f'<meta name="description" content="{about}"><meta property="og:title" content="Merchant AI">'
                         f'<meta property="og:description" content="{about}">')
            text = text.replace("<title>", head + "<title>", 1)
            assert head in text, name
        target.write_text(text, encoding="utf-8", newline="\n")
    demo = (ROOT / "site/demo.js").read_text(encoding="utf-8").replace("__BASE__", BASE)
    (out / "demo.js").write_text(demo, encoding="utf-8", newline="\n")
    shutil.copyfile(ROOT / "site/demo.css", out / "demo.css")
    (out / ".nojekyll").touch()


def main():
    out = Path(sys.argv[1]).resolve()
    out.mkdir(parents=True, exist_ok=True)
    if any(out.iterdir()):
        raise SystemExit(f"{out} is not empty")
    here = Path.cwd()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as work:
        os.chdir(work)  # Tools write maps and logs to ./outputs, which must not touch the project.
        try:
            data = record(Path(work))
        finally:
            os.chdir(here)
    pages(out)
    font(out)
    (out / "demo-data.json").write_text(data, encoding="utf-8", newline="\n")
    print(f"Built {out} with {len(data) // 1024} KB of recorded data")


if __name__ == "__main__":
    main()
