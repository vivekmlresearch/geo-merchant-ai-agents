"""Local ADK specialists. Only public skill guidance is cached across merchants."""
import hashlib
import json
import os
import re
from functools import lru_cache
from pathlib import Path

from . import trace, customer
from .tracking import tracked
import httpx
from google.adk.agents import BaseAgent
from google.adk.events import Event
from google.adk.runners import InMemoryRunner
from google.adk.skills import load_skill_from_dir
from google.genai import types

ROOT = Path(__file__).parent
ROLES = json.loads((ROOT / "commerce.json").read_text())
ALIASES = {"earnings": "profit", "profits": "profit", "revenue": "profit", "costs": "margin",
           "stocks": "stock", "restock": "reorder", "replenishment": "reorder", "rivals": "competition",
           "prices": "price", "sales": "demand", "pricing": "price", "simulation": "simulate"}


def select(text):
    terms = {ALIASES.get(word, word) for word in re.findall(r"[\w-]+", text.casefold())}
    scored = []
    for key, role in ROLES.items():
        matches = len(terms.intersection(role["words"].split())) + 3 * (key in terms)
        if matches:
            scored.append((matches, key))
    roles = [k for _, k in sorted(scored, reverse=True)[:3]] or ["ceo"]
    if len(roles) == 1:
        roles.append(ROLES[roles[0]]["partner"])
    return tuple(roles)


@lru_cache(maxsize=20)
def guidance(role):
    return load_skill_from_dir(ROOT / "skills" / ("mv-" + role)).instructions.split("\n\n")[1]


@lru_cache(maxsize=20)
def skill_revision(role):
    import hashlib
    return hashlib.sha256((ROOT / "skills" / ("mv-" + role) / "SKILL.md").read_bytes()).hexdigest()[:12]


@lru_cache(maxsize=256)
def public_advice(intent):
    return tuple(guidance(k) for k in intent)


def sampled(run_id):
    pct = max(0, min(100, int(os.getenv("EVAL_SAMPLE_PERCENT", "5"))))
    return int(hashlib.sha256(run_id.encode()).hexdigest()[:8], 16) % 100 < pct


class Specialist(BaseAgent):
    rule: str
    fact: str

    async def _run_async_impl(self, ctx):
        text = f"{self.description} · {self.fact} {self.rule}"
        yield Event(author=self.name, content=types.Content(role="model", parts=[types.Part(text=text)]))


class CustomerSpecialist(Specialist):
    observations: dict
    experiments: list[dict]

    async def _run_async_impl(self, ctx):
        self.experiments = customer.ideas(**self.observations)
        self.fact = self.experiments[0]["action"]
        trace.mark("tool", "Customer experiment selection")
        async for event in super()._run_async_impl(ctx):
            yield event


class DecisionTeam(BaseAgent):
    async def _run_async_impl(self, ctx):
        for agent in self.sub_agents:
            key = agent.name.removesuffix("_agent").replace("_", "-")
            trace.mark("agent", agent.description, skill="mv-" + key, tech=[1,2,3])
            async for event in agent.run_async(ctx):
                yield event


def specialists(question, facts=None, focus=None, observations=None):
    """Pick and build the agents for a question: (role keys, agents, customer agent or None)."""
    selected = select(question)
    if focus:
        selected = tuple(dict.fromkeys((focus, *selected)))[:3]
    trace.mark("route", ("Lead specialist selected" if focus else "Topic and partner selection") +
               " / " + ", ".join(selected))
    agents = []
    customer_agent = None
    for key, rule in zip(selected, public_advice(selected)):
        options = dict(name=key.replace("-", "_") + "_agent", description=ROLES[key]["name"],
                       rule=rule, fact=(facts or {}).get(key, "More evidence may be needed."))
        if key == "customer" and observations is not None:
            customer_agent = CustomerSpecialist(**options, observations=observations, experiments=[])
            agents.append(customer_agent)
        else:
            agents.append(Specialist(**options))
    return selected, agents, customer_agent


async def stream(agents, question):
    """Yield each ADK event from the team as it happens."""
    team = DecisionTeam(name="merchantverse", sub_agents=agents)
    runner = InMemoryRunner(app=tracked(team.name, team))
    try:
        session = await runner.session_service.create_session(app_name=runner.app_name, user_id="flow")
        message = types.Content(role="user", parts=[types.Part(text=question)])
        async for event in runner.run_async(user_id="flow", session_id=session.id, new_message=message):
            yield event
    finally:
        await runner.close()


async def consult(question, facts=None, focus=None, observations=None):
    selected, agents, customer_agent = specialists(question, facts, focus, observations)
    team = DecisionTeam(name="merchantverse", sub_agents=agents)
    runner = InMemoryRunner(app=tracked(team.name, team))
    try:
        events = await runner.run_debug("Review the submitted decision.", quiet=True)
        notes = [event.content.parts[0].text for event in events if event.content and event.content.parts]
    finally:
        await runner.close()
    trace.mark("result", f"{len(notes)} specialist responses")
    result = {"agents": list(selected), "notes": notes}
    if customer_agent is not None:
        result["ideas"] = customer_agent.experiments
    return result


async def narrate(report, complex_task):
    """Opt in to local Ollama or a separately supplied Gemini free-project key. No paid retry."""
    prompt = ("Summarize one reversible action in 80 words. Use only supplied facts. "
              "Do not calculate or infer new figures.\n" + "\n".join(report["notes"])[:1400])
    try:
        if complex_task and os.getenv("MV_LOCAL_ONLY") != "1" and os.getenv("MV_ALLOW_GEMINI") == "1" and os.getenv("MV_GEMINI_KEY"):
            trace.mark("model", "Gemini requested")
            from google import genai
            async with genai.Client(vertexai=False, api_key=os.environ["MV_GEMINI_KEY"]).aio as client:
                result = await client.models.generate_content(
                    model=os.environ["MV_GEMINI_MODEL"], contents=prompt,
                    config=types.GenerateContentConfig(max_output_tokens=240, temperature=0.1))
                if result.text:
                    trace.mark("model", "Gemini response", tech=[15])
                    return "Gemini", result.text[:1000]
        elif os.getenv("MV_GEMMA_MODEL", "").startswith("gemma") and "cloud" not in os.environ["MV_GEMMA_MODEL"].lower():
            trace.mark("model", "Local Gemma")
            async with httpx.AsyncClient(timeout=35, trust_env=False) as client:
                result = await client.post("http://127.0.0.1:11434/api/generate",
                    json={"model": os.environ["MV_GEMMA_MODEL"], "prompt": prompt,
                          "stream": False, "options": {"num_predict": 160, "temperature": 0.1}})
                text = result.raise_for_status().json()["response"][:1000]
                trace.mark("model", "Gemma response", tech=[22])
                return "Local Gemma", text
    except Exception:
        trace.mark("fallback", "Model unavailable, used rules")
        return "Rules", "Model unavailable. Use the calculations and checks below."
    trace.mark("model", "Local rules")
    return "Rules", "Review the calculations and checks before approving a plan."


class CommerceRouter(BaseAgent):
    """Stateless local A2A interface. No workspace records are exposed."""

    async def _run_async_impl(self, ctx):
        question = " ".join(part.text or "" for part in (ctx.user_content.parts or []))[:500]
        report = await consult(question)
        yield Event(author=self.name, content=types.Content(role="model", parts=[
            types.Part(text="\n".join(report["notes"]))]))
