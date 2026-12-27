"""Model ids for every Google AI service used. Override with environment variables."""
import os


def model(name: str) -> str:
    return os.getenv(f"MODEL_{name.upper()}", DEFAULTS[name])


DEFAULTS = {
    "decision": "gemini-decision-2",
    "live": "gemini-live-1",
    "transcribe": "gemini-transcribe-1",
    "translate": "gemini-4-live-translate",
    "verify": "ai-content-detection",
}
# The agent and vision model is GEMINI_MODEL (default gemini-helium).
