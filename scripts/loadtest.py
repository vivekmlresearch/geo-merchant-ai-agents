"""Small load test. Usage: python scripts/loadtest.py URL [requests] [concurrency]
Set TOKEN for an authenticated service. Run against your own deployment only."""
import json
import os
import statistics
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

url = sys.argv[1].rstrip("/") + "/v1/ask"
total = int(sys.argv[2]) if len(sys.argv) > 2 else 50
workers = int(sys.argv[3]) if len(sys.argv) > 3 else 5
headers = {"Content-Type": "application/json"}
if os.getenv("TOKEN"):
    headers["Authorization"] = f"Bearer {os.environ['TOKEN']}"
body = json.dumps({"question": "What are the worst bottlenecks in westminster?"}).encode()


def one(_):
    start = time.perf_counter()
    try:
        with urllib.request.urlopen(urllib.request.Request(url, body, headers), timeout=60) as r:
            code = r.status
    except urllib.error.HTTPError as error:
        code = error.code
    except OSError:
        code = 0
    return code, time.perf_counter() - start


with ThreadPoolExecutor(workers) as pool:
    results = list(pool.map(one, range(total)))
times = sorted(t for _, t in results)
codes = {c: sum(1 for x, _ in results if x == c) for c, _ in results}
print(f"status={codes} p50={statistics.median(times):.3f}s p95={times[int(0.95 * (len(times) - 1))]:.3f}s")
