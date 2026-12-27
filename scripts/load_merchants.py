"""Isolated local HTTP exercise. Run python scripts/load_merchants.py from repo root."""
import asyncio
import os
from pathlib import Path
import socket
import sys
import tempfile
import time

import httpx
import uvicorn
from fastapi import Header

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


async def main():
    if os.getenv("K_SERVICE"):
        raise RuntimeError("Local tests only")
    os.environ.pop("MERCHANT_DATABASE", None)
    os.environ.update(GEO_AGENT_DEMO="0", AUTH_MODE="firebase", REQUIRE_SUBSCRIPTION="0")
    from server.app import app, identity

    async def principal(x_test_owner: str = Header()):
        return x_test_owner

    app.dependency_overrides[identity] = principal
    with tempfile.TemporaryDirectory() as work, socket.socket() as sock:
        os.environ["MERCHANT_DB_PATH"] = str(Path(work) / "test.sqlite")
        sock.bind(("127.0.0.1", 0))
        url = f"http://127.0.0.1:{sock.getsockname()[1]}/v1/merchant"
        server = uvicorn.Server(uvicorn.Config(app, log_level="error", access_log=False))
        task = asyncio.create_task(server.serve(sockets=[sock]))
        while not server.started:
            if task.done():
                await task
                raise RuntimeError("Startup failed")
            await asyncio.sleep(.02)
        times = []
        limit = asyncio.Semaphore(25)
        start = time.perf_counter()
        try:
            async with httpx.AsyncClient(timeout=30, trust_env=False) as client:
                async def request(method, path, owner, **kwargs):
                    at = time.perf_counter()
                    res = await client.request(method, url + path, headers={"x-test-owner": str(owner)}, **kwargs)
                    times.append(1000 * (time.perf_counter() - at))
                    res.raise_for_status()
                    return res.json()

                async def workflow(i):
                    async with limit:
                        name = f"Test {i}"
                        await request("PUT", "/profile", i, json={"name": name, "category": "test", "area": "test"})
                        await request("PUT", "/metrics", i, json={"day": "2025-01-01", "calls": i, "views": i, "visits": i})
                        d = await request("GET", "", i)
                        assert d["profile"]["name"] == name and d["history"][0]["calls"] == i

                results = await asyncio.gather(*(workflow(i) for i in range(1000)), return_exceptions=True)
                failed = [r for r in results if isinstance(r, BaseException)]
                elapsed = time.perf_counter() - start
                times.sort()
                print(f"1000 local tenants, concurrency 25, {len(times)} responses, {len(failed)} failed workflows, "
                      f"{elapsed:.1f}s, {len(times)/elapsed:.1f} req/s, p95 {times[int(.95*len(times))]:.1f}ms")
                if failed:
                    raise failed[0]
        finally:
            server.should_exit = True
            await task
            app.dependency_overrides.clear()
            from server import merchant
            merchant.local_db().close()
            merchant._local_db.cache_clear()


if __name__ == "__main__":
    asyncio.run(main())
