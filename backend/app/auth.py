"""Authentication dependency verifying Google OAuth ID tokens directly."""

from __future__ import annotations

from dataclasses import dataclass

from fastapi import Depends, HTTPException, Request, status

from app.config import Settings, get_settings

GOOGLE_ISSUERS = {"accounts.google.com", "https://accounts.google.com"}


@dataclass(frozen=True)
class AuthenticatedUser:
    id: str  # Google unique user ID ("sub")
    email: str | None = None
    name: str | None = None
    picture: str | None = None


def verify_google_id_token(token: str, settings: Settings) -> AuthenticatedUser:
    """Validate a Google ID token against GOOGLE_CLIENT_ID and return the user."""
    if not settings.google_client_id:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="GOOGLE_CLIENT_ID is not configured on the server.",
        )

    try:
        from google.auth.transport import requests as google_requests
        from google.oauth2 import id_token

        claims = id_token.verify_oauth2_token(
            token,
            google_requests.Request(),
            settings.google_client_id,
        )
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired Google authentication token.",
        ) from exc

    issuer = claims.get("iss")
    sub = claims.get("sub")
    if issuer not in GOOGLE_ISSUERS or not sub:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid Google token issuer or subject.",
        )

    return AuthenticatedUser(
        id=str(sub),
        email=claims.get("email"),
        name=claims.get("name"),
        picture=claims.get("picture"),
    )


def get_current_user(
    request: Request,
    settings: Settings = Depends(get_settings),
) -> AuthenticatedUser:
    """Extract and verify a Google ID token from the Authorization Bearer header."""
    auth_header = request.headers.get("Authorization", "")
    if not auth_header.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Bearer authorization token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    token = auth_header.removeprefix("Bearer ").strip()
    if not token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Empty Bearer authorization token.",
            headers={"WWW-Authenticate": "Bearer"},
        )

    verifier = getattr(request.app.state, "token_verifier", None)
    if verifier is not None:
        return verifier(token)

    return verify_google_id_token(token, settings)
