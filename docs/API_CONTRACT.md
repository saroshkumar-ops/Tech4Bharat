# SwarnaSetu API Contract (v0.1.0)

This contract defines the exact request/response schemas and demo payloads for SwarnaSetu. Frontend mocks and Task C/F route handlers must conform strictly to these shapes.

## Global Rules & Conventions

1. **Decimal Strings (Zero-Drift):** All weights (`3 dp` grams), percentages (`2 dp`), money (`2 dp` INR), and confidence (`2 dp`) are serialized as **JSON strings** (e.g., `"54.250"`, `"3.50"`, `"1.899"`, `"4500.00"`). Requests must send strings (or exact integers) rather than floating-point numbers.
2. **Ghat Rounding Rule:** `agreed_ghat_g` is computed as `(issued_weight_g * agreed_ghat_pct / 100)` quantized to `0.001` using `ROUND_HALF_EVEN`.
   - Demo job: `54.250 * 3.50 / 100 = 1.89875` -> **`"1.899"`**.
3. **Dual-Party Settlement:** A job moves to `SETTLED` only after **both** `jeweller` and `karigar` submit `/approve` (and variance is within `±0.005g`).
4. **Error Envelope:** All errors return:
   ```json
   {
     "error": "validation_error",
     "detail": "..."
   }
   ```

---

## 1. System Health (Implemented in Task A)

### `GET /api/health`

**Response `200 OK`:**
```json
{
  "status": "ok",
  "db": "connected",
  "version": "0.1.0"
}
```

---

## 2. Vision OCR

### `POST /api/jobs/ocr` *(Service in Task C; Route wired in Task F)*

Accepts `multipart/form-data` with field `file` (scale image, and optional `chit_file` when paired). Returns **unconfirmed candidate values** (`requires_human_confirmation: true`); model `confidence` is an uncalibrated hint, not calibrated accuracy.

**Response `200 OK` (`OcrResult` — backward-compatible single/combined candidate shape):**
```json
{
  "weight_grams": "54.250",
  "purity_karat": "22K",
  "ornament_type": "Temple Bangles",
  "notes": "Handwritten chit: Ramesh - urgent wedding batch",
  "confidence": "0.85",
  "suggested_craft_type": "PLAIN_HANDCRAFTED",
  "requires_human_confirmation": true,
  "prompt_version": "2026.12.1-vision"
}
```

**Service Output (`IssueCandidates` from `extract_issue_candidates`):**
When called with scale + optional chit (or on `PARTIAL` / `FAILED` extraction), `extract_issue_candidates()` returns full provenance, per-field `field_status` (`"CANDIDATE" | "MISSING" | "CONFLICT"`), typed `issues`, `ocr_result` (nullable on `FAILED`/`CONFLICT`), and `failure_code` (`"TIMEOUT" | "PROVIDER_ERROR" | "MALFORMED_OUTPUT" | "INVALID_IMAGE" | "UNSUPPORTED_MIME" | "IMAGE_TOO_LARGE"`):
```json
{
  "status": "PARTIAL",
  "failure_code": null,
  "message": "Weight conflict between scale and chit; human confirmation required.",
  "prompt_version": "2026.12.1-vision",
  "evidence_digests": {
    "scale": "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855",
    "chit": "8f434346648f6b96df89dda901c5176b10a6d83961dd3c1ac88b59b2dc327aa4"
  },
  "weight_grams": null,
  "purity_karat": "22K",
  "ornament_type": "Temple Bangles",
  "notes": "Wedding batch",
  "requested_ghat_pct": "3.50",
  "piece_rate_wage": "4500.00",
  "due_date": "2026-12-15",
  "karigar_name": "Ramesh",
  "ocr_result": null,
  "field_status": {
    "weight_grams": "CONFLICT",
    "purity_karat": "CANDIDATE",
    "ornament_type": "CANDIDATE"
  },
  "issues": [
    {
      "code": "WEIGHT_CONFLICT_BETWEEN_IMAGES",
      "field": "weight_grams",
      "message": "Scale shows 54.250 g while chit states 54.244 g (difference 0.006 g > 0.005 g). Please confirm the correct weight manually."
    }
  ],
  "suggested_craft_type": "PLAIN_HANDCRAFTED",
  "requires_human_confirmation": true
}
```

---

## 3. Issue Gold Job Order

### `POST /api/jobs/issue`

**Request (`IssueJobRequest`):**
```json
{
  "jeweller_id": 1,
  "karigar_id": 1,
  "ornament_type": "Temple Bangles",
  "craft_type": "PLAIN_HANDCRAFTED",
  "purity_karat": "22K",
  "issued_weight_g": "54.250",
  "agreed_ghat_pct": "3.50",
  "piece_rate_wage": "4500.00",
  "due_date": "2026-12-15T18:00:00Z",
  "scale_photo_path": "/uploads/scale_54250.jpg",
  "notes": "Wedding set pair",
  "wastage_acknowledged": false
}
```

**Response `201 Created` (`JobOut`, GREEN Wastage Example):**
```json
{
  "id": "11111111-1111-4111-8111-111111111101",
  "jeweller_id": 1,
  "karigar_id": 1,
  "ornament_type": "Temple Bangles",
  "craft_type": "PLAIN_HANDCRAFTED",
  "purity_karat": "22K",
  "issued_weight_g": "54.250",
  "agreed_ghat_pct": "3.50",
  "agreed_ghat_g": "1.899",
  "wastage_status": "GREEN",
  "wastage_note": "3.50% ghat is within the usual 3.00-4.00% for plain handcrafted work (1.899g vs usual 1.628-2.170g on 54.250g).",
  "wastage": {
    "policy_version": "2026.12.1-indicative",
    "status": "GREEN",
    "direction": "WITHIN",
    "craft_type": "PLAIN_HANDCRAFTED",
    "band_min_pct": "3.00",
    "band_max_pct": "4.00",
    "ghat_pct": "3.50",
    "allowed_ghat_g": "1.899",
    "band_min_g": "1.628",
    "band_max_g": "2.170",
    "excess_g": "0.000",
    "shortfall_g": "0.000",
    "excess_value_inr": null,
    "party_at_risk": "NONE",
    "message": "3.50% ghat is within the usual 3.00-4.00% for plain handcrafted work (1.899g vs usual 1.628-2.170g on 54.250g).",
    "requires_acknowledgement": false,
    "message_key": "wastage.within_band",
    "params": {
      "policy_version": "2026.12.1-indicative",
      "status": "GREEN",
      "direction": "WITHIN",
      "craft_type": "PLAIN_HANDCRAFTED",
      "craft_label": "plain handcrafted",
      "ghat_pct": "3.50",
      "band_min_pct": "3.00",
      "band_max_pct": "4.00",
      "issued_weight_g": "54.250",
      "allowed_ghat_g": "1.899",
      "band_min_g": "1.628",
      "band_max_g": "2.170",
      "excess_g": "0.000",
      "shortfall_g": "0.000",
      "party_at_risk": "NONE"
    }
  },
  "piece_rate_wage": "4500.00",
  "due_date": "2026-12-15T18:00:00Z",
  "status": "PENDING_KARIGAR_SIGN",
  "milestone": "ISSUED",
  "issue_hash": "a3f9c2e1b4d8f07192837465a1b2c3d4e5f60718293a4b5c6d7e8f9012345678",
  "scale_photo_path": "/uploads/scale_54250.jpg",
  "voice_audio_path": "/audio/11111111-1111-4111-8111-111111111101_kn.mp3",
  "voice_script": "Lakshmi Jewellers has issued 54.250g of 22K gold for Temple Bangles with 3.50% agreed ghat (1.899g). Please confirm to begin work.",
  "returned_ornament_g": null,
  "returned_scrap_g": null,
  "variance_g": null,
  "return_revision": 0,
  "jeweller_approved_at": null,
  "karigar_approved_at": null,
  "settlement_hash": null,
  "created_at": "2026-12-11T11:11:00Z",
  "updated_at": "2026-12-11T11:11:00Z"
}
```

**`wastage` Object Snippet (`RED` Guardrail Example — `12.00%` on `CASTING`, `54.250g`):**
```json
{
  "policy_version": "2026.12.1-indicative",
  "status": "RED",
  "direction": "ABOVE",
  "craft_type": "CASTING",
  "band_min_pct": "1.50",
  "band_max_pct": "2.50",
  "ghat_pct": "12.00",
  "allowed_ghat_g": "6.510",
  "band_min_g": "0.814",
  "band_max_g": "1.356",
  "excess_g": "5.154",
  "shortfall_g": "0.000",
  "excess_value_inr": "41232.00",
  "party_at_risk": "JEWELLER",
  "message": "12.00% ghat is well above the usual 1.50-2.50% for casting. On 54.250g this allows 6.510g of loss, 5.154g more than the band maximum. Please review before issuing.",
  "requires_acknowledgement": true,
  "message_key": "wastage.above_band",
  "params": {
    "policy_version": "2026.12.1-indicative",
    "status": "RED",
    "direction": "ABOVE",
    "craft_type": "CASTING",
    "craft_label": "casting",
    "ghat_pct": "12.00",
    "band_min_pct": "1.50",
    "band_max_pct": "2.50",
    "issued_weight_g": "54.250",
    "allowed_ghat_g": "6.510",
    "band_min_g": "0.814",
    "band_max_g": "1.356",
    "excess_g": "5.154",
    "shortfall_g": "0.000",
    "party_at_risk": "JEWELLER",
    "excess_value_inr": "41232.00"
  }
}
```

---

## 4. Karigar Co-Sign Confirmation

### `POST /api/jobs/{id}/confirm`

**Request (`ConfirmRequest`):**
```json
{
  "method": "voice",
  "voice_transcript": "Haudu, 54.250g 22K oppige ide"
}
```
(`method` must be `"tap"` or `"voice"`.)

**Response `200 OK` (`JobOut`):**
Same schema as `JobOut`, with `"status": "IN_PROGRESS"`.

---

## 5. Workshop Milestone Update

### `POST /api/jobs/{id}/milestone`

**Request (`MilestoneRequest`):**
```json
{
  "milestone": "CASTING",
  "note": "Primary bangle mold poured cleanly"
}
```
(`milestone` must be one of `ISSUED`, `CASTING`, `SETTING`, `POLISHING`, `READY`.)

**Response `200 OK` (`JobOut`):**
Same schema as `JobOut`, with `"milestone": "CASTING"`.

---

## 6. Return Gold & Zero-Drift Reconciliation

### `POST /api/jobs/{id}/return`

Checks `variance_g = issued_weight_g - (returned_ornament_g + returned_scrap_g + agreed_ghat_g)` against `±0.005g` (`5 mg`). Recording or re-submitting a return increments `return_revision` (`0 -> 1`, `1 -> 2`, ...) and **invalidates any earlier `jeweller_approved_at` / `karigar_approved_at` / `settlement_hash`**.

**Request (`ReturnRequest`, Clean-Balance Example):**
```json
{
  "returned_ornament_g": "50.150",
  "returned_scrap_g": "2.201"
}
```

**Response `200 OK` (`SettlementResult`, Balanced — `0.000g` Variance):**
```json
{
  "issued_g": "54.250",
  "ornament_g": "50.150",
  "scrap_g": "2.201",
  "agreed_ghat_g": "1.899",
  "variance_g": "0.000",
  "status": "BALANCED",
  "deficit_mg": 0,
  "surplus_mg": 0,
  "direction": "NONE",
  "implied_actual_loss_g": "1.900",
  "loss_pct_of_issued": "3.50",
  "ghat_used_pct": "100.05",
  "value_at_risk_inr": null,
  "message": "Balanced: 0.000g variance (0 mg), within ±0.005g tolerance. Ready for dual-party approval."
}
```

**Request (`ReturnRequest`, 31 mg Dispute Example):**
```json
{
  "returned_ornament_g": "50.120",
  "returned_scrap_g": "2.200"
}
```

**Response `200 OK` (`SettlementResult`, Dispute Flagged — `0.031g` Deficit):**
When `issued_g = "54.250"`, `agreed_ghat_g = "1.899"`, `ornament_g = "50.120"`, `scrap_g = "2.200"`:
```json
{
  "issued_g": "54.250",
  "ornament_g": "50.120",
  "scrap_g": "2.200",
  "agreed_ghat_g": "1.899",
  "variance_g": "0.031",
  "status": "DISPUTE_FLAGGED",
  "deficit_mg": 31,
  "surplus_mg": 0,
  "direction": "DEFICIT",
  "implied_actual_loss_g": "1.930",
  "loss_pct_of_issued": "3.56",
  "ghat_used_pct": "101.63",
  "value_at_risk_inr": null,
  "message": "Dispute flagged: 0.031g unaccounted deficit (31 mg) exceeds ±0.005g tolerance."
}
```

---

## 7. Dual-Party Settlement Approval

### `POST /api/jobs/{id}/approve`

Must be called once by `"jeweller"` and once by `"karigar"` for the **current `return_revision`**.
- `approving_revision`: must match `job.return_revision`. If a corrected return was submitted after a prior approval (`return_revision` incremented and prior approvals were cleared), approving an earlier revision fails with `StaleApprovalRevision` (`409 Conflict`).
- Only when both `jeweller_approved_at` and `karigar_approved_at` exist for the latest `return_revision` does the order transition to `"SETTLED"` and receive a revision-bound `settlement_hash`.

**Request (`ApprovalRequest`):**
```json
{
  "party": "karigar",
  "approving_revision": 1
}
```
(`party` must be `"jeweller"` or `"karigar"`; `approving_revision` is optional for legacy callers during Phase 1, recommended for all clients, and enforced when supplied.)

**Response `200 OK` (`JobOut`):**
Same schema as `JobOut`, with `return_revision`, `jeweller_approved_at` / `karigar_approved_at` populated, and `"status": "PENDING_SETTLEMENT_APPROVAL"` (after first party) or `"SETTLED"` (after both parties).

---

## 8. List & Fetch Jobs

### `GET /api/jobs`

Optional query parameters:
- `karigar_id` (`int`)
- `status` (`JobStatus`)

**Response `200 OK` (`list[JobOut]`):**
Array of `JobOut` objects ordered by `created_at DESC`.

### `GET /api/jobs/{id}`

**Response `200 OK` (`JobOut`):**
Single `JobOut` object.

---

## 9. Karigar Profile & KariKosh Trust Passport

### `GET /api/karigars/{id}`

Provides full karigar account access and KariKosh credit-readiness metrics.

**Response `200 OK`:**
```json
{
  "karigar": {
    "id": 1,
    "name": "Ramesh",
    "phone": "+919845010001",
    "preferred_language": "KN",
    "kari_kosh_score": 82,
    "jobs_completed": 14,
    "jobs_disputed": 0,
    "total_gold_handled_g": "412.750",
    "on_time_deliveries": 13
  },
  "kari_kosh": {
    "score": 82,
    "jobs_completed": 14,
    "jobs_disputed": 0,
    "on_time_rate": "92.86",
    "total_gold_handled_g": "412.750",
    "loan_readiness": "EXCELLENT",
    "recent_jobs": [
      {
        "id": "11111111-1111-4111-8111-111111111101",
        "jeweller_id": 1,
        "karigar_id": 1,
        "ornament_type": "Temple Bangles",
        "craft_type": "PLAIN_HANDCRAFTED",
        "purity_karat": "22K",
        "issued_weight_g": "54.250",
        "agreed_ghat_pct": "3.50",
        "agreed_ghat_g": "1.899",
        "wastage_status": "GREEN",
        "wastage_note": "3.50% ghat is within the usual 3.00-4.00% for plain handcrafted work (1.899g vs usual 1.628-2.170g on 54.250g).",
        "wastage": null,
        "piece_rate_wage": "4500.00",
        "due_date": "2026-12-15T18:00:00Z",
        "status": "PENDING_KARIGAR_SIGN",
        "milestone": "ISSUED",
        "issue_hash": "a3f9c2e1...",
        "scale_photo_path": null,
        "voice_audio_path": null,
        "voice_script": "Lakshmi Jewellers has issued 54.250g of 22K gold for Temple Bangles with 3.50% agreed ghat (1.899g). Please confirm to begin work.",
        "returned_ornament_g": null,
        "returned_scrap_g": null,
        "variance_g": null,
        "return_revision": 0,
        "jeweller_approved_at": null,
        "karigar_approved_at": null,
        "settlement_hash": null,
        "created_at": "2026-12-11T11:11:00Z",
        "updated_at": "2026-12-11T11:11:00Z"
      }
    ]
  }
}
```

---

## 10. Karigar Hash-Chained Ledger History

### `GET /api/karigars/{id}/ledger`

Returns all immutable, SHA-256 hash-chained `LedgerEventOut` records across jobs assigned to karigar `{id}`, ordered chronologically.

**Response `200 OK` (`list[LedgerEventOut]`):**
```json
[
  {
    "id": 1,
    "job_id": "11111111-1111-4111-8111-111111111101",
    "event_type": "JOB_ISSUED",
    "payload_json": "{\"agreed_ghat_g\":\"1.899\",\"agreed_ghat_pct\":\"3.50\",\"craft_type\":\"PLAIN_HANDCRAFTED\",\"issued_weight_g\":\"54.250\",\"jeweller\":\"Lakshmi Jewellers\",\"karigar_id\":1,\"ornament_type\":\"Temple Bangles\",\"piece_rate_wage\":\"4500.00\",\"purity_karat\":\"22K\"}",
    "prev_hash": "0000000000000000000000000000000000000000000000000000000000000000",
    "event_hash": "9e8d7c6b5a4f3e2d1c0b9a8f7e6d5c4b3a2f1e0d9c8b7a6f5e4d3c2b1a0f9e8d",
    "created_at": "2026-12-11T11:11:00Z"
  }
]
```
