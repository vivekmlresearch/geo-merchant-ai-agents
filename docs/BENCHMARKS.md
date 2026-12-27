# Measured results

## Local load test (26 Dec 2026)

`python scripts/benchmark.py --requests 2000 --concurrency 20` against one `uvicorn` process on a
2-CPU Linux container, synthetic demo data, common questions (cache and direct lookup only, **no AI model calls**).

| Requests | Errors | Requests/s | p50 | p95 | p99 |
|---|---|---|---|---|---|
| 2000 | 0 | 433 | 42 ms | 60 ms | 123 ms |

This measures the web layer. It says nothing about BigQuery or Gemini latency, or capacity on Cloud Run.

## Not yet measured

| Result | How to get it |
|---|---|
| ADK eval scores | Add the `GEMINI_API_KEY` secret; the `agent-eval` CI job uploads the log |
| Agent path p95 | `python scripts/benchmark.py --url URL --question "Why is westminster traffic bad and what should we do?"` |
| Cost per 1,000 questions | Add `--input-price` and `--output-price` from the current Gemini price list |
| Cloud Run capacity | Run the benchmark against your deployment with `ID_TOKEN` set |
