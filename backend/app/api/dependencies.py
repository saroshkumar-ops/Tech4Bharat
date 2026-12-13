"""FastAPI dependency providers for authentication, DB, clock, storage, and Vision OCR."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timezone

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.agents.agent_provider import AgentProvider, build_default_agent_provider
from app.agents.vision_agent import GeminiVisionProvider, VisionProvider
from app.agents.voice_agent import VoiceAgent
from app.core.auth import Actor, AuthError, verify_demo_token
from app.core.config import settings

_bearer_scheme = HTTPBearer(auto_error=False)


def get_clock() -> Callable[[], datetime]:
    """Dependency returning the current UTC clock callable (override in tests)."""
    return lambda: datetime.now(timezone.utc)


def get_vision_provider() -> VisionProvider:
    """Dependency returning the Vision OCR provider (override with FakeVisionProvider in tests)."""
    return GeminiVisionProvider()


def get_uploads_dir() -> str | None:
    """Dependency returning evidence upload directory override (None uses settings.UPLOADS_DIR)."""
    return None


def get_voice_agent() -> VoiceAgent:
    """Dependency returning the VoiceAgent configured with settings.media_dir."""
    return VoiceAgent(media_dir=settings.media_dir)


def get_agent_provider() -> AgentProvider:
    """Dependency returning the Phase 2 Assurance Agent provider."""
    return build_default_agent_provider()


def get_actor(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer_scheme),
    clock: Callable[[], datetime] = Depends(get_clock),
) -> Actor:
    """Verify the Bearer demo session token and return the authenticated `Actor`."""
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing Bearer authentication token.",
        )

    try:
        return verify_demo_token(credentials.credentials, now=clock())
    except AuthError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
        ) from exc
