"""Cryptographic hashing, canonical serialization, and SHA-256 hash-chain verification for SwarnaSetu.

All ledger and receipt hashes use deterministic `canonical_json` (sorted keys,
no whitespace, Decimals as fixed 3-dp strings, datetimes as UTC ISO-8601) and SHA-256.
Python `float` is strictly rejected.
"""

from __future__ import annotations

import copy
import hashlib
import json
from collections.abc import Mapping, Sequence
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation, ROUND_HALF_EVEN
from enum import Enum
from typing import Any

from pydantic import BaseModel

GENESIS_HASH: str = "0" * 64

_QUANTUM_3DP = Decimal("0.001")

_ISSUE_HASH_FIELDS: tuple[str, ...] = (
    "job_id",
    "jeweller_id",
    "karigar_id",
    "issued_weight_g",
    "purity_karat",
    "craft_type",
    "agreed_ghat_pct",
    "agreed_ghat_g",
    "due_date",
    "created_at",
)

_ISSUE_DECIMAL_FIELDS: frozenset[str] = frozenset(
    {"issued_weight_g", "agreed_ghat_pct", "agreed_ghat_g"}
)


class ChainVerification(BaseModel):
    """Result of verifying a SHA-256 hash-chained ledger sequence."""

    valid: bool
    length: int
    first_broken_index: int | None = None
    reason: str | None = None


def _to_utc_iso(value: datetime | str) -> str:
    """Normalize a datetime (or ISO string) to deterministic UTC ISO-8601 with trailing Z."""
    if isinstance(value, str):
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    elif isinstance(value, datetime):
        parsed = value
    else:
        raise TypeError(f"Expected datetime or ISO string, got {type(value).__name__}")

    if parsed.tzinfo is None:
        utc_dt = parsed.replace(tzinfo=timezone.utc)
    else:
        utc_dt = parsed.astimezone(timezone.utc)
    return utc_dt.isoformat().replace("+00:00", "Z")


def _to_decimal_3dp(value: Any) -> Decimal:
    """Coerce Decimal, int, or numeric string to a 3-dp Decimal while rejecting floats."""
    if isinstance(value, bool):
        raise TypeError("Boolean cannot be used as Decimal.")
    if isinstance(value, float):
        raise TypeError("float is not permitted; use Decimal or str.")
    try:
        dec = value if isinstance(value, Decimal) else Decimal(str(value).strip())
    except InvalidOperation as exc:
        raise ValueError(f"Invalid Decimal value: {value!r}") from exc
    if not dec.is_finite():
        raise ValueError("Decimal value must be finite.")
    return dec.quantize(_QUANTUM_3DP, rounding=ROUND_HALF_EVEN)


def _normalize_for_json(value: Any) -> Any:
    """Convert Python domain types into deterministic JSON-safe primitives without floats."""
    if isinstance(value, float):
        raise TypeError("float is not permitted in canonical_json; use Decimal or str.")
    if isinstance(value, Decimal):
        quantized = value.quantize(_QUANTUM_3DP, rounding=ROUND_HALF_EVEN)
        return format(quantized, "f")
    if isinstance(value, Enum):
        return value.value
    if isinstance(value, datetime):
        return _to_utc_iso(value)
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, Mapping):
        return {
            str(k): _normalize_for_json(v)
            for k, v in sorted(value.items(), key=lambda item: str(item[0]))
        }
    if isinstance(value, (list, tuple)):
        return [_normalize_for_json(item) for item in value]
    return value


def canonical_json(obj: Any) -> str:
    """Serialize obj to deterministic compact JSON (sorted keys, no whitespace, 3-dp Decimals, UTC ISO-8601)."""
    normalized = _normalize_for_json(obj)
    return json.dumps(normalized, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


def sha256_hex(payload: str | bytes) -> str:
    """Return the lowercase hexadecimal SHA-256 digest of a string or bytes payload."""
    raw = payload.encode("utf-8") if isinstance(payload, str) else payload
    return hashlib.sha256(raw).hexdigest()


def _extract_field(source: Any, key: str) -> Any:
    """Read key from a Mapping or attribute object."""
    if isinstance(source, Mapping):
        if key not in source:
            raise KeyError(f"Missing required field {key!r}.")
        return source[key]
    if hasattr(source, key):
        return getattr(source, key)
    raise KeyError(f"Missing required field {key!r}.")


def compute_issue_hash(job_fields: Mapping[str, Any] | Any) -> str:
    """Compute SHA-256 receipt hash over canonical job issuance terms."""
    canonical_terms: dict[str, Any] = {}
    for field in _ISSUE_HASH_FIELDS:
        if field == "job_id":
            if isinstance(job_fields, Mapping):
                val = job_fields["job_id"] if "job_id" in job_fields else job_fields["id"]
            elif hasattr(job_fields, "job_id"):
                val = getattr(job_fields, "job_id")
            else:
                val = getattr(job_fields, "id")
        else:
            val = _extract_field(job_fields, field)

        if field in _ISSUE_DECIMAL_FIELDS:
            val = _to_decimal_3dp(val)
        elif field in {"due_date", "created_at"}:
            val = _to_utc_iso(val)

        canonical_terms[field] = val

    return sha256_hex(canonical_json(canonical_terms))


def compute_event_hash(
    prev_hash: str | None,
    event_type: str | Enum,
    payload: Mapping[str, Any] | str,
    created_at: datetime | str,
    *,
    job_id: str | None = None,
) -> str:
    """Compute the SHA-256 link hash for a ledger event chained to prev_hash."""
    event_type_str = event_type.value if isinstance(event_type, Enum) else str(event_type)
    payload_obj = json.loads(payload) if isinstance(payload, str) else payload
    envelope: dict[str, Any] = {
        "prev_hash": prev_hash if prev_hash is not None else GENESIS_HASH,
        "event_type": event_type_str,
        "payload": payload_obj,
        "created_at": _to_utc_iso(created_at),
    }
    if job_id is not None:
        envelope["job_id"] = job_id
    return sha256_hex(canonical_json(envelope))


def compute_ledger_event_hash(
    job_id: str,
    event_type: str | Enum,
    payload: Mapping[str, Any] | str,
    prev_hash: str | None = None,
) -> str:
    """Backward-compatible Task A ledger event hash helper used by DB seeders."""
    event_type_str = event_type.value if isinstance(event_type, Enum) else str(event_type)
    payload_obj = json.loads(payload) if isinstance(payload, str) else payload
    envelope = {
        "job_id": job_id,
        "event_type": event_type_str,
        "payload": payload_obj,
        "prev_hash": prev_hash or GENESIS_HASH,
    }
    return sha256_hex(canonical_json(envelope))


def compute_settlement_hash(
    job_id: str,
    issued_g: Decimal,
    ornament_g: Decimal,
    scrap_g: Decimal,
    agreed_ghat_g: Decimal,
    variance_g: Decimal,
    status: str | Enum,
    jeweller_approved_at: datetime | str,
    karigar_approved_at: datetime | str,
    last_event_hash: str,
    return_revision: int = 0,
) -> str:
    """Compute SHA-256 receipt hash over final reconciliation figures, revision, approvals, and chain tip."""
    if jeweller_approved_at is None or karigar_approved_at is None:
        raise ValueError("Both jeweller_approved_at and karigar_approved_at are required for settlement hash.")
    if not last_event_hash:
        raise ValueError("last_event_hash is required for settlement hash.")
    if isinstance(return_revision, bool) or not isinstance(return_revision, int) or return_revision < 0:
        raise ValueError("return_revision must be a non-negative integer.")

    status_str = status.value if isinstance(status, Enum) else str(status)
    envelope = {
        "job_id": job_id,
        "return_revision": return_revision,
        "issued_g": _to_decimal_3dp(issued_g),
        "ornament_g": _to_decimal_3dp(ornament_g),
        "scrap_g": _to_decimal_3dp(scrap_g),
        "agreed_ghat_g": _to_decimal_3dp(agreed_ghat_g),
        "variance_g": _to_decimal_3dp(variance_g),
        "status": status_str,
        "jeweller_approved_at": _to_utc_iso(jeweller_approved_at),
        "karigar_approved_at": _to_utc_iso(karigar_approved_at),
        "last_event_hash": last_event_hash,
    }
    return sha256_hex(canonical_json(envelope))


def append_event(
    prev_event: Mapping[str, Any] | Any | None,
    event_type: str | Enum,
    payload: Mapping[str, Any],
    created_at: datetime,
    *,
    job_id: str | None = None,
) -> dict[str, Any]:
    """Purely construct the next hash-chained ledger event dict from the previous event."""
    if prev_event is None:
        prev_hash = GENESIS_HASH
        resolved_job_id = job_id
    else:
        prev_hash = _extract_field(prev_event, "event_hash")
        if job_id is not None:
            resolved_job_id = job_id
        elif isinstance(prev_event, Mapping):
            resolved_job_id = prev_event.get("job_id")
        else:
            resolved_job_id = getattr(prev_event, "job_id", None)

    event_type_str = event_type.value if isinstance(event_type, Enum) else str(event_type)
    normalized_payload = json.loads(canonical_json(payload))
    created_at_iso = _to_utc_iso(created_at)
    event_hash = compute_event_hash(
        prev_hash=prev_hash,
        event_type=event_type_str,
        payload=normalized_payload,
        created_at=created_at_iso,
        job_id=resolved_job_id,
    )

    event_dict: dict[str, Any] = {
        "event_type": event_type_str,
        "payload": normalized_payload,
        "prev_hash": prev_hash,
        "event_hash": event_hash,
        "created_at": created_at_iso,
    }
    if resolved_job_id is not None:
        event_dict["job_id"] = resolved_job_id
    return event_dict


def _short_preview(value: Any) -> str:
    """Safely format a hash value for diagnostic messages without assuming str."""
    if isinstance(value, str):
        return f"{value[:12]}..."
    return repr(value)


def _read_event_fields(
    ev: Mapping[str, Any] | Any,
) -> tuple[Any, str, Any, Any, Any, str | None, bool]:
    """Extract event fields and detect whether the event uses persisted `payload_json` format."""
    if isinstance(ev, Mapping):
        prev_hash = ev.get("prev_hash")
        event_type = ev["event_type"]
        if "payload" in ev:
            payload = ev["payload"]
            is_persisted = False
        else:
            payload = ev["payload_json"]
            is_persisted = True
        created_at = ev["created_at"]
        event_hash = ev["event_hash"]
        job_id = ev.get("job_id")
    else:
        prev_hash = getattr(ev, "prev_hash", None)
        event_type = getattr(ev, "event_type")
        if hasattr(ev, "payload"):
            payload = getattr(ev, "payload")
            is_persisted = False
        else:
            payload = getattr(ev, "payload_json")
            is_persisted = True
        created_at = getattr(ev, "created_at")
        event_hash = getattr(ev, "event_hash")
        job_id = getattr(ev, "job_id", None)

    event_type_str = event_type.value if isinstance(event_type, Enum) else str(event_type)
    return prev_hash, event_type_str, payload, created_at, event_hash, job_id, is_persisted


def verify_chain(events: Sequence[Mapping[str, Any] | Any]) -> ChainVerification:
    """Recompute every link and event hash to detect edits, deletions, insertions, or reordering."""
    length = len(events)
    if length == 0:
        return ChainVerification(valid=True, length=0, first_broken_index=None, reason=None)

    expected_prev = GENESIS_HASH
    expected_job_id: str | None = None

    for idx, ev in enumerate(events):
        try:
            prev_hash, event_type, payload, created_at, recorded_hash, job_id, is_persisted = _read_event_fields(ev)
        except (KeyError, AttributeError) as exc:
            return ChainVerification(
                valid=False,
                length=length,
                first_broken_index=idx,
                reason=f"Malformed event at index {idx}: {exc}",
            )

        if idx == 0:
            expected_job_id = job_id
            if not isinstance(prev_hash, str) or prev_hash != GENESIS_HASH:
                return ChainVerification(
                    valid=False,
                    length=length,
                    first_broken_index=idx,
                    reason=(
                        f"Genesis link broken at index {idx} ({event_type}): "
                        f"expected {_short_preview(GENESIS_HASH)}, got {_short_preview(prev_hash)}"
                    ),
                )
        else:
            if job_id != expected_job_id:
                return ChainVerification(
                    valid=False,
                    length=length,
                    first_broken_index=idx,
                    reason=(
                        f"Job association mismatch at index {idx} ({event_type}): "
                        f"expected job_id {expected_job_id!r}, got {job_id!r}"
                    ),
                )
            if not isinstance(prev_hash, str) or prev_hash != expected_prev:
                return ChainVerification(
                    valid=False,
                    length=length,
                    first_broken_index=idx,
                    reason=(
                        f"Chain link broken at index {idx} ({event_type}): "
                        f"expected prev_hash {_short_preview(expected_prev)}, got {_short_preview(prev_hash)}"
                    ),
                )

        if not isinstance(recorded_hash, str):
            return ChainVerification(
                valid=False,
                length=length,
                first_broken_index=idx,
                reason=f"Malformed event_hash at index {idx} ({event_type}): got {recorded_hash!r}",
            )

        try:
            if is_persisted:
                if not job_id:
                    return ChainVerification(
                        valid=False,
                        length=length,
                        first_broken_index=idx,
                        reason=f"Missing job_id for persisted event at index {idx} ({event_type}).",
                    )
                recomputed_hash = compute_ledger_event_hash(
                    job_id=job_id,
                    event_type=event_type,
                    payload=payload,
                    prev_hash=prev_hash,
                )
            else:
                recomputed_hash = compute_event_hash(
                    prev_hash=prev_hash,
                    event_type=event_type,
                    payload=payload,
                    created_at=created_at,
                    job_id=job_id,
                )
        except (TypeError, ValueError, json.JSONDecodeError) as exc:
            return ChainVerification(
                valid=False,
                length=length,
                first_broken_index=idx,
                reason=f"Invalid payload or timestamp at index {idx}: {exc}",
            )

        if recorded_hash != recomputed_hash:
            return ChainVerification(
                valid=False,
                length=length,
                first_broken_index=idx,
                reason=(
                    f"Hash mismatch at index {idx} ({event_type}): "
                    f"recorded {_short_preview(recorded_hash)} != recomputed {_short_preview(recomputed_hash)}"
                ),
            )

        expected_prev = recorded_hash

    return ChainVerification(valid=True, length=length, first_broken_index=None, reason=None)


def demo_tamper_check() -> tuple[ChainVerification, ChainVerification]:
    """Build a 4-event chain, tamper with a weight (54.250 -> 54.150), and print verification failure."""
    base_time = datetime(2026, 12, 11, 10, 0, 0, tzinfo=timezone.utc)
    job_id = "11111111-1111-4111-8111-111111111101"

    ev0 = append_event(
        None,
        "JOB_ISSUED",
        {"ornament_type": "Temple Bangles", "issued_weight_g": Decimal("54.250"), "agreed_ghat_g": Decimal("1.900")},
        base_time,
        job_id=job_id,
    )
    ev1 = append_event(
        ev0,
        "KARIGAR_CONFIRMED",
        {"karigar_id": 1, "method": "voice"},
        base_time.replace(hour=10, minute=15),
    )
    ev2 = append_event(
        ev1,
        "MILESTONE_UPDATED",
        {"milestone": "CASTING"},
        base_time.replace(hour=14, minute=0),
    )
    ev3 = append_event(
        ev2,
        "RETURN_SUBMITTED",
        {"returned_ornament_g": Decimal("50.150"), "returned_scrap_g": Decimal("2.200")},
        base_time.replace(hour=18, minute=30),
    )

    chain = [ev0, ev1, ev2, ev3]
    before = verify_chain(chain)

    tampered_chain = copy.deepcopy(chain)
    tampered_chain[0]["payload"]["issued_weight_g"] = "54.150"
    after = verify_chain(tampered_chain)

    print("=== SwarnaSetu Ledger Tamper Check ===")
    print(f"Original chain (len={before.length}): valid={before.valid}")
    print("Tampering event[0].payload['issued_weight_g']: 54.250 -> 54.150")
    print(
        f"Tampered chain (len={after.length}): valid={after.valid}, "
        f"first_broken_index={after.first_broken_index}, reason={after.reason}"
    )
    return before, after


if __name__ == "__main__":
    demo_tamper_check()
