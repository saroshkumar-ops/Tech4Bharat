"""Demo authentication routes (role selector issuing HMAC-signed Bearer tokens)."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.api.dependencies import get_clock
from app.core.auth import Actor, create_demo_token
from app.db.database import Jeweller, Karigar, get_db
from app.models.schemas import DemoLoginRequest, DemoLoginResponse
from app.services.errors import NotFoundError

router = APIRouter(prefix="/api/auth", tags=["auth"])


@router.post("/demo-login", response_model=DemoLoginResponse)
def demo_login(
    req: DemoLoginRequest,
    db: Session = Depends(get_db),
    clock: Callable[[], datetime] = Depends(get_clock),
) -> DemoLoginResponse:
    """Issue a signed demo token after verifying the requested actor exists in DB.

    IMPORTANT: Demo-grade role switcher for hackathon demonstration only;
    there are no passwords, OTPs, or production IdP checks.
    """
    if req.role == "jeweller":
        entity = db.get(Jeweller, req.id)
        if entity is None:
            raise NotFoundError(f"Jeweller {req.id} not found.")
    else:
        entity = db.get(Karigar, req.id)
        if entity is None:
            raise NotFoundError(f"Karigar {req.id} not found.")

    actor = Actor(role=req.role, id=entity.id)
    token, expires_at = create_demo_token(actor, now=clock())
    return DemoLoginResponse(
        access_token=token,
        role=actor.role,
        id=actor.id,
        name=entity.name,
        expires_at=expires_at,
    )
