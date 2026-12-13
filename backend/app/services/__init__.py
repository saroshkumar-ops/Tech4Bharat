"""Domain services for SwarnaSetu (HTTP-free, callable by API routes and agent tools)."""

from app.services.errors import (
    AuthzError,
    ConflictError,
    DomainValidationError,
    NotFoundError,
    ServiceError,
)
from app.services.job_service import (
    advance_milestone,
    approve_settlement,
    confirm_job,
    evaluate_wastage_policy,
    extract_ocr_candidates_for_actor,
    get_job_for_actor,
    get_job_ledger,
    get_job_snapshot,
    get_job_voice_contract,
    issue_job,
    list_jobs_for_actor,
    preview_reconciliation,
    submit_return,
)
from app.services.karigar_service import (
    get_karigar_ledger,
    get_karigar_profile,
    get_karikosh_breakdown,
    list_karigars_for_actor,
)

__all__ = [
    "AuthzError",
    "ConflictError",
    "DomainValidationError",
    "NotFoundError",
    "ServiceError",
    "advance_milestone",
    "approve_settlement",
    "confirm_job",
    "evaluate_wastage_policy",
    "extract_ocr_candidates_for_actor",
    "get_job_for_actor",
    "get_job_ledger",
    "get_job_snapshot",
    "get_job_voice_contract",
    "get_karigar_ledger",
    "get_karigar_profile",
    "get_karikosh_breakdown",
    "issue_job",
    "list_jobs_for_actor",
    "list_karigars_for_actor",
    "preview_reconciliation",
    "submit_return",
]
