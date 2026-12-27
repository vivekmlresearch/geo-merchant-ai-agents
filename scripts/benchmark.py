"""Measure latency, errors and token cost of POST /v1/agui.

    python scripts/benchmark.py --url http://localhost:8080 --requests 500 --concurrency 20
Set ID_TOKEN for a signed-in deployment. Give current Gemini prices to get a cost estimate:
--input-price and --output-price are US dollars per million tokens.
"""
import argparse
import json
import os
import statistics
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor

QUESTIONS = ["Where are cafes densest in shoreditch?", "Worst traffic bottlenecks in westminster?",
             "Find utility pole observations in san francisco"]


def one(args, index: int) -> dict:
    body = json.dumps({"messages": [{"id": "1", "role": "user",
                                     "content": args.question or QUESTIONS[index % len(QUESTIONS)]}]}).encode()
    headers = {"Content-Type": "application/json"}
    if token := os.getenv("ID_TOKEN"):
        headers["Authorization"] = f"Bearer {token}"
    start, ok, usage = time.perf_counter(), False, {}
    try:
        with urllib.request.urlopen(urllib.request.Request(f"{args.url}/v1/agui", body, headers), timeout=120) as r:
            for line in r.read().decode().splitlines():
                if line.startswith("data:"):
                    event = json.loads(line[5:])
                    ok |= event["type"] == "RUN_FINISHED"
                    if event.get("name") == "geo.usage":
                        usage = event["value"]
    except OSError:
        pass
    return {"ms": (time.perf_counter() - start) * 1000, "ok": ok, "usage": usage}


def summary(results: list, seconds: float, input_price=None, output_price=None) -> dict:
    times = sorted(r["ms"] for r in results if r["ok"])
    pct = lambda p: round(times[min(len(times) - 1, int(p * len(times)))], 1) if times else None
    tokens = {k: sum(r["usage"].get(k, 0) for r in results) for k in ("input", "output")}
    report = {"requests": len(results), "errors": len(results) - len(times),
              "requests_per_second": round(len(results) / seconds, 1),
              "p50_ms": pct(0.50), "p95_ms": pct(0.95), "p99_ms": pct(0.99),
              "mean_ms": round(statistics.fmean(times), 1) if times else None, "tokens": tokens}
    if input_price is not None and output_price is not None and results:
        cost = (tokens["input"] * input_price + tokens["output"] * output_price) / 1e6
        report["model_usd_per_1000_questions"] = round(cost / len(results) * 1000, 4)
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--url", default="http://localhost:8080")
    parser.add_argument("--requests", type=int, default=300)
    parser.add_argument("--concurrency", type=int, default=20)
    parser.add_argument("--question", help="use one question, for example one that needs the agent")
    parser.add_argument("--input-price", type=float)
    parser.add_argument("--output-price", type=float)
    args = parser.parse_args()
    start = time.perf_counter()
    with ThreadPoolExecutor(args.concurrency) as pool:
        results = list(pool.map(lambda i: one(args, i), range(args.requests)))
    print(json.dumps(summary(results, time.perf_counter() - start, args.input_price, args.output_price), indent=2))


if __name__ == "__main__":
    main()
