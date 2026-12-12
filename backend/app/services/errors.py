"""Domain exceptions raised by the HTTP-free service layer."""

from __future__ import annotations

from typing import Any


class ServiceError(Exception):
    """Base error mapped cleanly into `{error, detail}` API responses."""

    status_code: int = 400
    error_code: str = "service_error"

    def __init__(
        self,
        message: str,
        *,
        error_code: str | None = None,
        detail: Any = None,
    ) -> None:
        super().__init__(message)
        if error_code is not None:
            self.error_code = error_code
        self.detail: Any = detail if detail is not None else message


class AuthzError(ServiceError):
    """Raised when an authenticated actor is forbidden from an operation."""

    status_code = 403
    error_code = "forbidden"


class NotFoundError(ServiceError):
    """Raised when a resource does not exist or is invisible to the actor."""

    status_code = 404
    error_code = "not_found"


class ConflictError(ServiceError):
    """Raised for state-machine conflicts, stale revisions, or unacknowledged RED wastage."""

    status_code = 409
    error_code = "conflict"


class DomainValidationError(ServiceError):
    """Raised for invalid domain inputs (e.g. impossible returns, bad uploads)."""

    status_code = 422
    error_code = "validation_error"
