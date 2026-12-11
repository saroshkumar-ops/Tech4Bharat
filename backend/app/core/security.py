"""Cryptographic hashing stubs for tamper-evident SwarnaSetu ledger events.

NOTE: Full ledger verification, receipt signing, and chain audit helpers belong to Task B.
This module provides deterministic canonical JSON serialization and SHA-256 primitives
used by Task A (DB seeding) and Task B (settlement & audit engine).
"""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from typing import Any

GENESIS_HASH: str = "0" * 64


def _normalize_for_json(value: Any) -> Any:
    """Convert Python domain types into deterministic JSON-safe primitives without floats."""
    if isinstance(value, float):
        raise TypeError("float is not permitted in canonical_json; use Decimal or str.")
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Mapping):
        return {str(k): _normalize_for_json(v) for k, v in sorted(value.items(), key=lambda item: str(item[0]))}
    if isinstance(value, (list, tuple)):
        return [_normalize_for_json(item) for item in value]
    return value


def canonical_json(data: Any) -> str:
    """Serialize data to deterministic compact JSON with sorted keys and no floats."""
    normalized = _normalize_for_json(data)
    return json.dumps(normalized, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256_hex(payload: str | bytes) -> str:
    """Return the lowercase hexadecimal SHA-256 digest of a string or bytes payload."""
    raw = payload.encode("utf-8") if isinstance(payload, str) else payload
    return hashlib.sha256(raw).hexdigest()


def compute_ledger_event_hash(
    job_id: str,
    event_type: str | Enum,
    payload: Mapping[str, Any] | str,
    prev_hash: str | None = None,
) -> str:
    """Compute the SHA-256 hash for a ledger event chained to its predecessor."""
    event_type_str = event_type.value if isinstance(event_type, Enum) else str(event_type)
    payload_obj = json.loads(payload) if isinstance(payload, str) else payload
    envelope = {
        "job_id": job_id,
        "event_type": event_type_str,
        "payload": payload_obj,
        "prev_hash": prev_hash or GENESIS_HASH,
    }
    return sha256_hex(canonical_json(envelope))
