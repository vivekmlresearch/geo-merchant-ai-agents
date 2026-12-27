"""Model Armor prompt screening. Enabled by MODEL_ARMOR_TEMPLATE; fails closed when enabled."""
import os


class ArmorUnavailable(Exception):
    pass


def template() -> str:
    """projects/PROJECT/locations/LOCATION/templates/NAME"""
    return os.getenv("MODEL_ARMOR_TEMPLATE", "").strip()


def flagged(response: dict) -> bool:
    result = response.get("sanitizationResult") or {}
    if result.get("invocationResult") not in (None, "SUCCESS"):
        raise ArmorUnavailable("Model Armor did not complete every filter")
    state = result.get("filterMatchState")
    if state not in ("MATCH_FOUND", "NO_MATCH_FOUND"):
        raise ArmorUnavailable("Unexpected Model Armor response")
    return state == "MATCH_FOUND"


def screen(text: str, session=None) -> bool:
    """True when the prompt should be blocked."""
    name = template()
    location = name.split("/")[3]
    if session is None:
        import google.auth
        from google.auth.transport.requests import AuthorizedSession

        credentials, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
        session = AuthorizedSession(credentials)
    response = session.post(
        f"https://modelarmor.{location}.rep.googleapis.com/v1/{name}:sanitizeUserPrompt",
        json={"userPromptData": {"text": text}}, timeout=10)
    response.raise_for_status()
    return flagged(response.json())
