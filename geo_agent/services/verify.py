"""Verify AI: screen uploaded field photos before they are trusted. Allowlist access required."""
import base64

from ..config import settings
from .models import model

IMAGE_TYPES = ("image/jpeg", "image/png", "image/webp")
MAX_BYTES = 10 * 1024 * 1024


def request_body(image: bytes, mime_type: str) -> dict:
    if mime_type not in IMAGE_TYPES:
        raise ValueError(f"Image must be one of {IMAGE_TYPES}")
    if len(image) > MAX_BYTES:
        raise ValueError("Image is larger than 10 MB")
    return {"content": {"parts": [{"inlineData": {
        "mimeType": mime_type, "data": base64.b64encode(image).decode()}}]}}


def verdict(response: dict) -> dict:
    likelihood = response.get("aiGeneratedLikelihood", "AI_GENERATED_LIKELIHOOD_UNSPECIFIED")
    # A low score does not prove a photo is real, so only LOW and VERY_LOW skip review.
    return {"ai_generated_likelihood": likelihood,
            "needs_human_review": likelihood not in ("LOW", "VERY_LOW"),
            "content_credentials": [c.get("outcome") for c in response.get("c2pa", [])]}


def check_image(image: bytes, mime_type: str, session=None) -> dict:
    body = request_body(image, mime_type)
    if session is None:
        import google.auth
        from google.auth.transport.requests import AuthorizedSession

        credentials, _ = google.auth.default(scopes=["https://www.googleapis.com/auth/cloud-platform"])
        session = AuthorizedSession(credentials)
    url = (f"https://aiplatform.googleapis.com/v1/projects/{settings().project}/locations/global/"
           f"publishers/google/models/{model('verify')}:detectContent")
    response = session.post(url, json=body, timeout=30)
    response.raise_for_status()
    return verdict(response.json())
