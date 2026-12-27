"""Open the ADK developer console on geo_agent and save every run to AI traceability.

    python scripts/adk_web.py [--port 8001]
Settings come from geo_agent/.env. Loopback only: the ADK console has no sign-in.
"""
import argparse
import os
from pathlib import Path
import sys


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8001)
    opts = parser.parse_args()
    if os.getenv("K_SERVICE"):
        raise RuntimeError("The ADK console cannot run on Cloud Run")
    root = Path(__file__).resolve().parents[1]
    os.chdir(root)
    sys.path.insert(0, str(root))
    # Runs are saved to the local SQLite workspace, never to Firestore.
    os.environ.update(GEO_TRACK_RUNS="1", MERCHANT_DATABASE="")
    from google.adk.cli.cli_tools_click import main as adk
    adk(["web", "--host", "127.0.0.1", "--port", str(opts.port), str(root / "geo_agent")])


if __name__ == "__main__":
    main()
