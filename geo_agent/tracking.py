"""ADK plugin that records what each agent did: handoffs, timing, model calls, tokens and tools.

Rows go to `executions` on the current trace run, so they share its storage and tenant scope.
Prompts, tool arguments, tool results and error messages are never recorded.
"""
import asyncio
import logging
import os
import sys
import time

from google.adk.apps import App
from google.adk.plugins.base_plugin import BasePlugin

from . import trace

log = logging.getLogger("geo.tracking")
MAX_EXECUTIONS = 100
MAX_TOOLS = 50


def tracked(name, agent):
    """App with tracking on. Use this for every Runner."""
    return App(name=name, root_agent=agent, plugins=[AgentTracker()])


def _elapsed(run):
    return round((time.perf_counter() - run["clock"]) * 1000, 1)


def _close(run, row, status):
    row["status"] = status
    row["duration"] = round(_elapsed(run) - row["ms"], 1)


class AgentTracker(BasePlugin):
    def __init__(self, name="agent_tracker"):
        super().__init__(name=name)
        self._console = {}  # session id -> (run, context token), for runs started outside the server
        self._calls = {}  # function call id -> start time

    def _run(self, session_id):
        console = self._console.get(session_id)
        return console[0] if console else trace.current.get()

    def _find(self, context):
        """The run and the open row for the agent behind a callback."""
        run = self._run(context.session.id)
        for row in reversed(run.get("executions", []) if run else []):
            if (row["invocation"], row["agent"], row["status"]) == (
                    context.invocation_id, context.agent_name, "running"):
                return run, row
        return run, None

    # Runs. The server opens its own trace; `adk web` has none, so scripts/adk_web.py asks for one here.
    async def before_run_callback(self, *, invocation_context):
        session_id = invocation_context.session.id
        if session_id in self._console:  # ADK sends no callback for a cancelled run
            await self._finish(session_id, "Interrupted")
        if trace.current.get() is None and os.getenv("GEO_TRACK_RUNS") == "1":
            token = trace.begin("ADK console")
            self._console[session_id] = (trace.current.get(), token)

    async def after_run_callback(self, *, invocation_context):
        await self._finish(invocation_context.session.id)

    async def on_run_error_callback(self, *, invocation_context, error):
        await self._finish(invocation_context.session.id, type(error).__name__)

    async def _finish(self, session_id, failure=None):
        run, token = self._console.pop(session_id, (None, None))
        if run is None:
            return
        if failure:
            trace.fail(failure, run)
        rows = run.get("executions", [])
        trace.mark("usage", "Model tokens", run, input=sum(r["input"] for r in rows),
                   output=sum(r["output"] for r in rows))
        try:
            from server import ledger
            await ledger.persist("local:127.0.0.1", trace.snapshot(run))
        except Exception:
            log.warning("Could not save ADK console run %s", run["id"], exc_info=True)
        try:
            trace.current.reset(token)
        except ValueError:  # finished in another task; that context ends with it
            pass

    # Agents
    async def before_agent_callback(self, *, agent, callback_context):
        session_id = callback_context.session.id
        run = self._run(session_id)
        if run is None:
            return
        if session_id in self._console:
            trace.mark("agent", agent.name, run)
        rows = run.setdefault("executions", [])
        if len(rows) >= MAX_EXECUTIONS:
            run["truncated"] = True
            return
        owner = agent.parent_agent.name if agent.parent_agent else None
        parent = next((r["id"] for r in reversed(rows) if r["invocation"] == callback_context.invocation_id and (
            r["handoff"] == agent.name or (r["agent"] == owner and r["status"] == "running"))), None)
        rows.append({"id": len(rows), "parent": parent, "agent": agent.name,
                     "invocation": callback_context.invocation_id, "ms": _elapsed(run), "duration": None,
                     "status": "running", "handoff": None, "models": 0, "input": 0, "output": 0, "tools": []})

    async def after_agent_callback(self, *, agent, callback_context):
        run, row = self._find(callback_context)
        if row:
            # ADK also calls this while handling a cancellation, such as a client disconnect.
            cut_off = isinstance(sys.exc_info()[1], asyncio.CancelledError)
            _close(run, row, "interrupted" if cut_off else "completed")

    async def on_agent_error_callback(self, *, agent, callback_context, error):
        run, row = self._find(callback_context)
        if row:
            row["error"] = type(error).__name__
            _close(run, row, "failed")

    # Models
    async def before_model_callback(self, *, callback_context, llm_request):
        _, row = self._find(callback_context)
        if row:
            row["models"] += 1

    async def after_model_callback(self, *, callback_context, llm_response):
        _, row = self._find(callback_context)
        usage = llm_response.usage_metadata
        if row and usage and not llm_response.partial:
            row["input"] += usage.prompt_token_count or 0
            row["output"] += (usage.candidates_token_count or 0) + (usage.thoughts_token_count or 0)

    # Tools
    async def before_tool_callback(self, *, tool, tool_args, tool_context):
        self._calls[tool_context.function_call_id] = time.perf_counter()

    async def after_tool_callback(self, *, tool, tool_args, tool_context, result):
        self._tool(tool, tool_context, "failed" if isinstance(result, dict) and result.get("status") == "error"
                   else "completed")
        run, row = self._find(tool_context)
        if row and (target := tool_context.actions.transfer_to_agent):
            row["handoff"] = target
            _close(run, row, "completed")  # ADK sends no end callback to an agent that hands off

    async def on_tool_error_callback(self, *, tool, tool_args, tool_context, error):
        self._tool(tool, tool_context, "failed")

    def _tool(self, tool, context, status):
        started = self._calls.pop(context.function_call_id, None)
        _, row = self._find(context)
        if row and started is not None and len(row["tools"]) < MAX_TOOLS:
            row["tools"].append({"name": tool.name, "status": status,
                                 "ms": round((time.perf_counter() - started) * 1000, 1)})

    async def close(self):
        for session_id in list(self._console):
            await self._finish(session_id, "Interrupted")
