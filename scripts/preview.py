"""Run the new UI locally with synthetic data: no API key, cloud project or packages needed.

    python scripts/preview.py            # then open http://localhost:8080

Questions that need the full AI agent are answered by `uvicorn server.app:app` instead.
"""
import asyncio
import json
import os
import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
os.environ["GEO_AGENT_DEMO"] = "1"
os.environ["USE_DECISIONS"] = "0"

from geo_agent.services.protect import MemoryStore  # noqa: E402
from server import agui, explain  # noqa: E402

STATIC = ROOT / "server" / "static"
STORE = MemoryStore()


async def demo_agent(text, user, session_id=None):
    return {"answer": "This question needs the full AI agent, which is not running in preview mode. "
                      "Try one of the suggestions below.", "layers": {}}


class Handler(SimpleHTTPRequestHandler):
    extensions_map = {**SimpleHTTPRequestHandler.extensions_map, ".js": "text/javascript",
                      ".webmanifest": "application/manifest+json"}

    def _json(self, value):
        data = json.dumps(value).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        if self.path == "/config":
            return self._json({"maps_key": os.getenv("GOOGLE_MAPS_API_KEY", "")})
        if self.path == "/v1/explain":
            return self._json({"tech": explain.TECH})
        return super().do_GET()

    def do_POST(self):
        if self.path != "/v1/agui":
            return self.send_error(404)
        try:
            length = int(self.headers.get("Content-Length", "0"))
            assert 0 < length <= 64 * 1024
            body = json.loads(self.rfile.read(length))
            assert isinstance(body, dict)
        except (ValueError, AssertionError):
            return self.send_error(400)
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()

        async def pump():
            async for chunk in agui.stream(body, STORE, demo_agent, "preview"):
                self.wfile.write(chunk.encode())
                self.wfile.flush()

        asyncio.run(pump())


if __name__ == "__main__":
    port = int(os.getenv("PORT", "8080"))
    print(f"Geo Agents preview (synthetic data): http://localhost:{port}")
    ThreadingHTTPServer(("127.0.0.1", port), partial(Handler, directory=str(STATIC))).serve_forever()
