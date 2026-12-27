"""Identity Platform (Firebase Auth) ID-token verification."""
import os


class AuthError(Exception):
    pass


def check_app(token: str) -> None:
    """Firebase App Check: only your own apps may call the API. Enabled by APP_CHECK=1."""
    if os.getenv("APP_CHECK", "0") != "1":
        return
    if not token:
        raise AuthError("Missing App Check token")
    import firebase_admin
    from firebase_admin import app_check

    try:
        if not firebase_admin._apps:
            firebase_admin.initialize_app()
        app_check.verify_token(token)
    except Exception as error:
        raise AuthError("Invalid App Check token") from error


def authenticate(header: str, client_host: str = "") -> str:
    mode = os.getenv("AUTH_MODE", "firebase")
    if mode == "none":
        if os.getenv("K_SERVICE"):  # set by Cloud Run
            raise AuthError("AUTH_MODE=none is not allowed on Cloud Run")
        return f"local:{client_host}"
    if not header or not header.startswith("Bearer "):
        raise AuthError("Missing bearer token")
    from google.auth.transport import requests
    from google.oauth2 import id_token

    try:
        claims = id_token.verify_firebase_token(
            header[7:], requests.Request(), audience=os.environ["GOOGLE_CLOUD_PROJECT"])
    except ValueError as error:
        raise AuthError("Invalid token") from error
    project = os.environ["GOOGLE_CLOUD_PROJECT"]
    if not claims or claims.get("iss") != f"https://securetoken.google.com/{project}" or not claims.get("sub"):
        raise AuthError("Invalid token")
    if os.getenv("K_SERVICE") and claims.get("email_verified") is not True:
        raise AuthError("Verify your email before signing in.")
    return claims["sub"]
