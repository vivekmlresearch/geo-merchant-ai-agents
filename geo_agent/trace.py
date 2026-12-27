"""Per-invocation instrumentation. Never attach prompts, tool payloads or credentials."""
from contextvars import ContextVar
from datetime import datetime, timezone
import time
import uuid

current = ContextVar("merchant_run", default=None)


def begin(kind):
    return current.set({"id": uuid.uuid4().hex, "kind": kind, "started": datetime.now(timezone.utc).isoformat(),
                        "clock": time.perf_counter(), "steps": [], "agents": [], "status": "completed"})


def mark(step, label, run=None, **metadata):
    run = current.get() if run is None else run
    if run is None:
        return
    if step == "agent" and label not in run["agents"] and len(run["agents"]) < 40:
        run["agents"].append(label)
    if len(run["steps"]) < 100:
        run["steps"].append({"type": step, "label": label[:160], "ms": round((time.perf_counter()-run["clock"])*1000),
                             **metadata})
    else:
        run["truncated"] = True


def fail(reason, run=None):
    run = current.get() if run is None else run
    if run is not None:
        run["status"] = "failed"
        mark("error", reason, run)


def relate(proposal):
    if current.get() is not None:
        current.get()["proposal"] = str(proposal)


def snapshot(run=None):
    """Copy of a finished run. Agents still open were cut off by a cancellation or error."""
    run = current.get() if run is None else run
    elapsed = (time.perf_counter()-run["clock"])*1000
    copy = {**{k:v for k,v in run.items() if k != "clock"}, "duration": round(elapsed)}
    if "executions" in run:
        copy["executions"] = [{**row, "status": "interrupted", "duration": round(elapsed-row["ms"], 1)}
                              if row["status"] == "running" else row for row in run["executions"]]
    return copy
