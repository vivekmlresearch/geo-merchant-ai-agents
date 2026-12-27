"""Local-only MerchantVerse entry point. Does not load a cloud .env."""
import argparse
import os
from pathlib import Path
import sys

import uvicorn


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--a2a", action="store_true")
    opts = parser.parse_args()
    if os.getenv("K_SERVICE"):
        raise RuntimeError("Local launcher cannot run on Cloud Run")
    root = Path(__file__).resolve().parents[1]
    os.chdir(root)
    sys.path.insert(0, str(root))
    os.environ.update(MV_LOCAL_ONLY="1", MV_BATCH="1", GEO_AGENT_DEMO="0", AUTH_MODE="none",
                      REQUIRE_SUBSCRIPTION="0", OTEL_TO_CLOUD="0", USE_DECISIONS="0", APP_CHECK="0",
                      MERCHANT_DATABASE="", REDIS_URL="", AGENT_ENGINE_ID="", MEMORY_BANK="0",
                      GEO_MCP="", MV_ALLOW_GEMINI="0", GOOGLE_MAPS_API_KEY="", GOOGLE_PLACES_SERVER_KEY="")
    uvicorn.run("server.a2a_app:app" if opts.a2a else "server.app:app",
                host="127.0.0.1", port=8081 if opts.a2a else 8080)


if __name__ == "__main__":
    main()
