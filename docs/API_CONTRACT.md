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

### `POST /api/jobs/ocr`

Accepts `multipart/form-data` with field `file` (scale / handwritten chit image).

**Response `200 OK` (`OcrResult`):**
```json
{
  "weight_grams": "54.250",
  "purity_karat": "22K",
  "ornament_type": "Temple Bangles",
  "notes": "Handwritten chit: Ramesh - urgent wedding batch",
  "confidence": "0.97"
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
  "craft_type": "CASTING",
  "purity_karat": "22K",
  "issued_weight_g": "54.250",
  "agreed_ghat_pct": "3.50",
  "piece_rate_wage": "4500.00",
  "due_date": "2026-12-15T18:00:00Z",
  "scale_photo_path": "/uploads/scale_54250.jpg",
  "notes": "Wedding set pair"
}
```

**Response `201 Created` (`JobOut`):**
```json
{
  "id": "11111111-1111-4111-8111-111111111101",
  "jeweller_id": 1,
  "karigar_id": 1,
  "ornament_type": "Temple Bangles",
  "craft_type": "CASTING",
  "purity_karat": "22K",
  "issued_weight_g": "54.250",
  "agreed_ghat_pct": "3.50",
  "agreed_ghat_g": "1.899",
  "wastage_status": "GREEN",
  "wastage_note": "Approved 3.50% ghat for intricate Temple Bangles casting.",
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
  "jeweller_approved_at": null,
  "karigar_approved_at": null,
  "settlement_hash": null,
  "created_at": "2026-12-11T11:11:00Z",
  "updated_at": "2026-12-11T11:11:00Z"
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

Checks `variance_g = issued_weight_g - (returned_ornament_g + returned_scrap_g + agreed_ghat_g)` against `±0.005g` (`5 mg`).

**Request (`ReturnRequest`, Balanced Example):**
```json
{
  "returned_ornament_g": "50.150",
  "returned_scrap_g": "2.201"
}
```

**Response `200 OK` (`SettlementResult`, Balanced):**
```json
{
  "issued_g": "54.250",
  "ornament_g": "50.150",
  "scrap_g": "2.201",
  "agreed_ghat_g": "1.899",
  "variance_g": "0.000",
  "status": "BALANCED",
  "deficit_mg": 0,
  "message": "Balanced with 0.000g variance (within +/-0.005g tolerance). Ready for dual-party approval."
}
```

**Response `200 OK` (`SettlementResult`, Dispute Flagged Example):**
When `returned_ornament_g = "50.120"`, `returned_scrap_g = "2.200"`, `agreed_ghat_g = "1.899"`:
```json
{
  "issued_g": "54.250",
  "ornament_g": "50.120",
  "scrap_g": "2.200",
  "agreed_ghat_g": "1.899",
  "variance_g": "0.031",
  "status": "DISPUTE_FLAGGED",
  "deficit_mg": 31,
  "message": "Deficit of 31 mg exceeds +/-5 mg tolerance. Dispute flagged for joint review."
}
```

---

## 7. Dual-Party Settlement Approval

### `POST /api/jobs/{id}/approve`

Must be called once by `"jeweller"` and once by `"karigar"`. Only when both `jeweller_approved_at` and `karigar_approved_at` are set does the order transition to `"SETTLED"` and receive a `settlement_hash`.

**Request (`ApprovalRequest`):**
```json
{
  "party": "karigar"
}
```
(`party` must be `"jeweller"` or `"karigar"`.)

**Response `200 OK` (`JobOut`):**
Same schema as `JobOut`, with `jeweller_approved_at` / `karigar_approved_at` populated and `"status": "PENDING_SETTLEMENT_APPROVAL"` (after first party) or `"SETTLED"` (after both parties).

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
        "craft_type": "CASTING",
        "purity_karat": "22K",
        "issued_weight_g": "54.250",
        "agreed_ghat_pct": "3.50",
        "agreed_ghat_g": "1.899",
        "wastage_status": "GREEN",
        "wastage_note": "Approved 3.50% ghat for intricate Temple Bangles casting.",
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
    "payload_json": "{\"agreed_ghat_g\":\"1.899\",\"agreed_ghat_pct\":\"3.50\",\"craft_type\":\"CASTING\",\"issued_weight_g\":\"54.250\",\"jeweller\":\"Lakshmi Jewellers\",\"karigar_id\":1,\"ornament_type\":\"Temple Bangles\",\"piece_rate_wage\":\"4500.00\",\"purity_karat\":\"22K\"}",
    "prev_hash": "0000000000000000000000000000000000000000000000000000000000000000",
    "event_hash": "9e8d7c6b5a4f3e2d1c0b9a8f7e6d5c4b3a2f1e0d9c8b7a6f5e4d3c2b1a0f9e8d",
    "created_at": "2026-12-11T11:11:00Z"
  }
]
```
