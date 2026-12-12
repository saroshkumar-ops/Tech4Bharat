"""Demo-grade HMAC-SHA256 actor token signing and verification.

IMPORTANT: This module provides demo-grade session tokens so hackathon judges
and users can switch between jeweller and karigar roles cleanly without
sending spoofable client-side `party` fields. It is NOT production
authentication (there are no passwords, OTPs, or external identity providers).
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import secrets
from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, ConfigDict, field_validator

from app.core.config import get_settings

logger = logging.getLogger(__name__)

_EPHEMERAL_DEV_SECRET: str | None = None


class AuthError(Exception):
    """Raised when demo authentication fails or is misconfigured."""


class Actor(BaseModel):
    """Server-verified identity derived from a signed demo token."""

    model_config = ConfigDict(frozen=True)

    role: Literal["jeweller", "karigar"]
    id: int

    @field_validator("id", mode="before")
    @classmethod
    def _coerce_id(cls, value: int | str) -> int:
        """Accept integer IDs or positive numeric strings."""
        if isinstance(value, bool):
            raise ValueError("Actor id must be an integer, not bool.")
        if isinstance(value, str):
            stripped = value.strip()
            if not stripped or not stripped.isdigit():
                raise ValueError("Actor id must be a positive integer.")
            parsed = int(stripped)
        elif isinstance(value, int):
            parsed = value
        else:
            raise ValueError("Actor id must be an integer.")
        if parsed <= 0:
            raise ValueError("Actor id must be positive.")
        return parsed


def reset_ephemeral_auth_secret() -> None:
    """Clear the cached ephemeral secret (primarily for tests)."""
    global _EPHEMERAL_DEV_SECRET
    _EPHEMERAL_DEV_SECRET = None


def get_auth_secret() -> str:
    """Return the configured AUTH_SECRET or an ephemeral dev secret.

    In production (`ENV == "production"`), missing `AUTH_SECRET` raises
    `AuthError` / `RuntimeError` rather than falling back silently.
    """
    global _EPHEMERAL_DEV_SECRET
    settings = get_settings()
    configured = (settings.AUTH_SECRET or "").strip()
    if configured:
        return configured

    if settings.ENV.strip().lower() == "production":
        raise RuntimeError(
            "AUTH_SECRET must be configured when ENV=production; refusing to start."
        )

    if _EPHEMERAL_DEV_SECRET is None:
        _EPHEMERAL_DEV_SECRET = secrets.token_urlsafe(32)
        logger.warning(
            "AUTH_SECRET is not set; generated an ephemeral development secret. "
            "Tokens will be invalidated when the process restarts. "
            "(Demo auth only — not production security.)"
        )
    return _EPHEMERAL_DEV_SECRET


def ensure_auth_configured() -> None:
    """Validate auth configuration at application startup."""
    get_auth_secret()


def _b64url_encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64url_decode(encoded: str) -> bytes:
    padding = "=" * (-len(encoded) % 4)
    return base64.urlsafe_b64decode(encoded + padding)


def _normalize_utc(dt: datetime | None) -> datetime:
    if dt is None:
        return datetime.now(timezone.utc)
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def create_demo_token(
    actor: Actor,
    *,
    now: datetime | None = None,
    ttl_s: int | None = None,
    secret: str | None = None,
) -> tuple[str, datetime]:
    """Create a signed HMAC-SHA256 demo token and return `(token, expires_at)`."""
    settings = get_settings()
    issued_at = _normalize_utc(now)
    effective_ttl = ttl_s if ttl_s is not None else settings.AUTH_TOKEN_TTL_S
    if effective_ttl <= 0:
        raise ValueError("ttl_s must be positive.")

    iat_ts = int(issued_at.timestamp())
    exp_ts = iat_ts + int(effective_ttl)
    expires_at = datetime.fromtimestamp(exp_ts, tz=timezone.utc)

    header = {"alg": "HS256", "typ": "SS-DEMO"}
    payload = {
        "role": actor.role,
        "id": actor.id,
        "iat": iat_ts,
        "exp": exp_ts,
    }
    signing_input = (
        f"{_b64url_encode(json.dumps(header, separators=(',', ':'), sort_keys=True).encode('utf-8'))}."
        f"{_b64url_encode(json.dumps(payload, separators=(',', ':'), sort_keys=True).encode('utf-8'))}"
    )
    key = (secret if secret is not None else get_auth_secret()).encode("utf-8")
    sig = hmac.new(key, signing_input.encode("ascii"), hashlib.sha256).digest()
    token = f"{signing_input}.{_b64url_encode(sig)}"
    return token, expires_at


def verify_demo_token(
    token: str,
    *,
    now: datetime | None = None,
    secret: str | None = None,
) -> Actor:
    """Verify an HMAC-SHA256 demo token and return the authenticated `Actor`."""
    if not token or not isinstance(token, str):
        raise AuthError("Missing authentication token.")

    parts = token.strip().split(".")
    if len(parts) != 3:
        raise AuthError("Malformed authentication token.")

    header_b64, payload_b64, sig_b64 = parts
    signing_input = f"{header_b64}.{payload_b64}".encode("ascii")

    try:
        key = (secret if secret is not None else get_auth_secret()).encode("utf-8")
    except RuntimeError as exc:
        raise AuthError(str(exc)) from exc

    expected_sig = hmac.new(key, signing_input, hashlib.sha256).digest()
    try:
        provided_sig = _b64url_decode(sig_b64)
    except Exception as exc:
        raise AuthError("Invalid token signature encoding.") from exc

    if not hmac.compare_digest(expected_sig, provided_sig):
        raise AuthError("Invalid authentication token signature.")

    try:
        header = json.loads(_b64url_decode(header_b64).decode("utf-8"))
        payload = json.loads(_b64url_decode(payload_b64).decode("utf-8"))
    except Exception as exc:
        raise AuthError("Invalid authentication token payload.") from exc

    if not isinstance(header, dict) or header.get("alg") != "HS256":
        raise AuthError("Unsupported token algorithm.")
    if not isinstance(payload, dict):
        raise AuthError("Invalid token claims.")

    exp_ts = payload.get("exp")
    if not isinstance(exp_ts, int) or isinstance(exp_ts, bool):
        raise AuthError("Missing token expiry.")

    now_ts = int(_normalize_utc(now).timestamp())
    if now_ts >= exp_ts:
        raise AuthError("Authentication token has expired.")

    try:
        return Actor(role=payload.get("role"), id=payload.get("id"))
    except Exception as exc:
        raise AuthError("Invalid actor claims in token.") from exc
