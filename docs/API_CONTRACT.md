# SwarnaSetu API Contract (v0.1.0)

This contract defines the exact request/response schemas and demo payloads for SwarnaSetu. Frontend mocks and Task C/F route handlers must conform strictly to these shapes.

## Global Rules & Conventions

1. **Decimal Strings (Zero-Drift):** All weights (`3 dp` grams), percentages (`2 dp`), money (`2 dp` INR), and confidence (`2 dp`) are serialized as **JSON strings** (e.g., `"54.250"`, `"3.50"`, `"1.899"`, `"4500.00"`). Requests must send strings (or exact integers) rather than floating-point numbers.
2. **Ghat Rounding Rule:** `agreed_ghat_g` is computed as `(issued_weight_g * agreed_ghat_pct / 100)` quantized to `0.001` using `ROUND_HALF_EVEN`.
   - Demo job: `54.250 * 3.50 / 100 = 1.89875` -> **`"1.899"`**.
3. **Server-Derived Actor Identity (Demo Auth):** All `/api/jobs*` and `/api/karigars*` endpoints require `Authorization: Bearer <token>` obtained from `POST /api/auth/demo-login`. The server derives `party` (`"jeweller"` or `"karigar"`) exclusively from the verified token — never from client payload fields.
   - *Honesty note:* This is demo-grade role authentication for hackathon judges (HMAC-SHA256 signed with `AUTH_SECRET`); it is **not** production security (no passwords, OTPs, or external identity provider).
4. **Dual-Party Settlement:** A job moves to `SETTLED` only after **both** authenticated `jeweller` and `karigar` submit `/approve` for the current `return_revision`.
5. **Cross-Tenant Scoping & Access Matrix:**
   - Cross-job / unrelated-karigar reads & actions consistently return `404 Not Found` (never leaking whether a foreign ID exists).
   - Wrong-role actions (e.g., a karigar calling `/issue`, `/return`, or `GET /api/karigars`) return `403 Forbidden`.
6. **Error Envelope & Status Codes:** All errors return:
   ```json
   {
     "error": "validation_error",
     "detail": "..."
   }
   ```
   | HTTP Status | `error` Code | Cause |
   |---|---|---|
   | `401 Unauthorized` | `unauthorized` | Missing, malformed, tampered, or expired Bearer token |
   | `403 Forbidden` | `forbidden` | Wrong role for endpoint, or body `party` contradicts token |
   | `404 Not Found` | `not_found` | Missing entity or cross-tenant job/karigar access |
   | `409 Conflict` | `invalid_transition` / `stale_approval_revision` / `wastage_acknowledgement_required` / `milestone_regression` / `variance_acceptance_required` | Illegal state transition, stale revision, milestone regression, unacknowledged RED wastage (with full `WastageCheck` in `detail`) |
   | `422 Unprocessable Entity` | `validation_error` | Negative/float weights, invalid/bad upload image, impossible returns (>5% over issued) |

---

## 0. Demo Authentication

### `POST /api/auth/demo-login` *(Public)*

Issues a signed Bearer token for an existing `jeweller` or `karigar` in the database.

**Request (`DemoLoginRequest`):**
```json
{
  "role": "jeweller",
  "id": 1
}
```

**Response `200 OK` (`DemoLoginResponse`):**
```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IlNTLURFTU8ifQ...",
  "token_type": "bearer",
  "role": "jeweller",
  "id": 1,
  "name": "Lakshmi Jewellers",
  "expires_at": "2026-12-12T18:00:00Z",
  "demo_only": true,
  "notice": "Demo authentication only (no password/OTP). Not for production security."
}
```

Seeded demo IDs:
- Jeweller `1`: `"Lakshmi Jewellers"` (`{"role": "jeweller", "id": 1}`)
- Karigar `1`: `"Ramesh"` (`KN`, `{"role": "karigar", "id": 1}`)
- Karigar `2`: `"Imran"` (`HI`, `{"role": "karigar", "id": 2}`)
- Karigar `3`: `"Venkat"` (`TE`, `{"role": "karigar", "id": 3}`)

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

### `POST /api/jobs/ocr` *(Jeweller only)*

Accepts `multipart/form-data` with required `scale_image` (or legacy `file`) and optional `chit_image`. Validates magic bytes/size, stores SHA-256 content-addressed evidence files under `UPLOADS_DIR` (invalid images return `422`), and extracts **unconfirmed candidate values** (`requires_human_confirmation: true`). Provider timeouts/errors return **HTTP `200 OK`** with `status: "FAILED"` and typed `failure_code` so workflows degrade gracefully.

**Response `200 OK` (`IssueCandidates`):**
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

### `POST /api/jobs/issue` *(Jeweller only)*

If `check_wastage()` evaluates to `RED` and `wastage_acknowledged` is `false`, returns **`409 Conflict`** with `error: "wastage_acknowledgement_required"` and the full `WastageCheck` object in `detail` (advisory guardrail; succeeds once acknowledged). `voice_script` and `voice_audio_url` remain `null` placeholders until Task E integration.

**Request (`IssueJobRequest`):**
```json
{
  "karigar_id": 1,
  "ornament_type": "Temple Bangles",
  "craft_type": "PLAIN_HANDCRAFTED",
  "purity_karat": "22K",
  "issued_weight_g": "54.250",
  "agreed_ghat_pct": "3.50",
  "piece_rate_wage": "4500.00",
  "due_date": "2026-12-15T18:00:00Z",
  "scale_evidence_digest": null,
  "chit_evidence_digest": null,
  "notes": "Wedding set pair",
  "wastage_acknowledged": false
}
```

**Response `200 OK` (`JobOut`, GREEN Wastage Example):**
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
  "voice_audio_path": null,
  "voice_audio_url": null,
  "voice_script": null,
  "returned_ornament_g": null,
  "returned_scrap_g": null,
  "variance_g": null,
  "return_revision": 0,
  "jeweller_approved_at": null,
  "karigar_approved_at": null,
  "settlement_hash": null,
  "wage_cleared_at": null,
  "wage_clearance_note": null,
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

### `POST /api/jobs/{id}/return` *(Jeweller only)*

Allowed from `IN_PROGRESS` or `DISPUTE_FLAGGED` (re-weigh). Checks `variance_g = issued_weight_g - (returned_ornament_g + returned_scrap_g + agreed_ghat_g)` against `±0.005g` (`5 mg`). Recording or re-submitting a return increments `return_revision` (`0 -> 1`, `1 -> 2`, ...) and **invalidates any earlier `jeweller_approved_at` / `karigar_approved_at` / `settlement_hash`**. Returns `{settlement, job}`.

**Request (`ReturnRequest`, Clean-Balance Example):**
```json
{
  "returned_ornament_g": "50.150",
  "returned_scrap_g": "2.201"
}
```

**Response `200 OK` (`ReturnWithJobOut`, Balanced — `0.000g` Variance):**
```json
{
  "settlement": {
    "issued_g": "54.250",
    "ornament_g": "50.150",
    "scrap_g": "2.201",
    "agreed_ghat_g": "1.899",
    "variance_g": "0.000",
    "status": "BALANCED",
    "deficit_mg": 0,
    "surplus_mg": 0,
    "direction": "NONE",
    "implied_actual_loss_g": "1.899",
    "loss_pct_of_issued": "3.50",
    "ghat_used_pct": "100.00",
    "value_at_risk_inr": null,
    "message": "Balanced: 0.000g variance (0 mg), within ±0.005g tolerance. Ready for dual-party approval."
  },
  "job": { "...JobOut with status=PENDING_SETTLEMENT_APPROVAL, return_revision=1..." }
}
```

**Request (`ReturnRequest`, 31 mg Dispute Example):**
```json
{
  "returned_ornament_g": "50.120",
  "returned_scrap_g": "2.200"
}
```

**Response `200 OK` (`ReturnWithJobOut`, Dispute Flagged — `0.031g` Deficit):**
When `issued_g = "54.250"`, `agreed_ghat_g = "1.899"`, `ornament_g = "50.120"`, `scrap_g = "2.200"`:
```json
{
  "settlement": {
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
  },
  "job": { "...JobOut with status=DISPUTE_FLAGGED, return_revision=1..." }
}
```

---

### `POST /api/jobs/{id}/reconcile-preview` *(Either party of job — Read-Only)*

Pure hypothetical reconciliation against contracted `issued_weight_g` and `agreed_ghat_g`. Mutates zero database rows or ledger events.

**Request (`ReconcilePreviewRequest`):**
```json
{
  "ornament_g": "50.150",
  "scrap_g": "2.201"
}
```

**Response `200 OK` (`SettlementResult`):** Same shape as `settlement` above.

---

## 7. Dual-Party Settlement Approval

### `POST /api/jobs/{id}/approve` *(Jeweller & Karigar of job)*

Must be called once by authenticated `"jeweller"` and once by authenticated `"karigar"` for the **current `return_revision`**.
- **Actor-derived party:** `party` is derived strictly from the server-verified Bearer token. `party` in the request body is optional/deprecated and rejected (`403`) if it contradicts the token.
- `approving_revision`: must match `job.return_revision`. Approving a prior revision returns `409 Conflict` (`stale_approval_revision`).
- `accept_variance`: required (`true`) when approving from `DISPUTE_FLAGGED` (both parties knowingly accept the variance); defaults to `false`.
- **Dual settlement completion:** Once both parties approve the latest revision, status becomes `SETTLED`, `settlement_hash` binds to both timestamps + `return_revision` + chain tip, `wage_cleared_at` marks the piece-rate wage as cleared in the demo ledger (no payment integration), and the karigar's `KariKosh` score updates exactly once. Repeat calls by the same party or after `SETTLED` are idempotent no-ops.

**Request (`ApprovalRequest`):**
```json
{
  "approving_revision": 1,
  "accept_variance": false
}
```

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

### `GET /api/jobs/{id}/ledger` *(Either party of job)*

**Response `200 OK` (`JobLedgerOut`):**
Returns `job_id`, chronologically ordered `events`, and live SHA-256 `chain_verification` (`{valid, length, first_broken_index, reason}`).

### `GET /api/jobs/{id}/voice?lang=kn|hi|te` *(Either party of job)*

Generates a deterministic vernacular contract script and cached neural TTS audio file served under `/media/voice/<digest>.mp3`. If `lang` is omitted, defaults to the assigned karigar's `preferred_language`. On TTS synthesis failure, degrades gracefully to `engine: "BROWSER_TTS"` and `audio_url: null`.

**Response `200 OK` (`VoiceContractOut`):**
```json
{
  "language": "kn",
  "script": "...",
  "audio_url": "/media/voice/9f8e7d6c5b4a3210.mp3",
  "engine": "EDGE_TTS",
  "script_sha256": "9f8e7d6c5b4a3210..."
}
```

---

## 8b. Live Advisory Wastage Check

### `POST /api/wastage/check` *(Public, Read-Only)*

Stateless guardrail endpoint used by the Jeweller Counter before issuing a job. Accepts either `wastage_pct` (frontend) or `ghat_pct`.

**Request (`WastageCheckRequest`):**
```json
{
  "craft_type": "PLAIN_HANDCRAFTED",
  "wastage_pct": "3.50",
  "issued_weight_g": "54.250"
}
```

**Response `200 OK` (`WastageCheck`):**
Returns `WastageCheck` with both `allowed_ghat_g` and `agreed_ghat_g` (`"1.899"`), `status` (`GREEN` | `AMBER` | `RED`), `party_at_risk`, `requires_acknowledgement`, `message`, `message_key`, and `params`.

---

## 8c. Phase 2 Assurance Agent & Evidence

### `POST /api/jobs/{id}/evidence` *(Job's Jeweller or Karigar)*

Accepts `multipart/form-data` with `file` (JPEG/PNG/WEBP) and `kind` (`"return_scale"` | `"scrap_scale"`). Persists content-addressed file under `MEDIA_DIR/evidence/` and records provenance in `evidence_records` scoped to `job.return_revision`.

### `POST /api/jobs/{id}/investigate` *(Job's Jeweller or Karigar)*

Runs the bounded Phase 2 Assurance Agent (`get_job_snapshot`, `reconcile_return`, `list_evidence`, `extract_scale_reading`, `simulate_reconciliation`, `request_evidence`) and persists an `AgentRun` in `agent_runs`. Strictly advisory (`human_approval_required: true` always; never settles or modifies custody weights). Idempotent on the same `return_revision` until new evidence is uploaded.

### `GET /api/jobs/{id}/agent-runs` *(Job's Jeweller or Karigar)*

Returns `list[AgentRun]` ordered newest first. Prior runs are automatically marked `"status": "STALE"` when a new return weighing is submitted via `POST /api/jobs/{id}/return`.

---

## 9. Karigar Profile, KariKosh Trust Passport & Scoped Directory

### `GET /api/karigars` *(Jeweller only; `403` for karigar)*

Lists only karigars with whom the authenticated jeweller shares at least one job order.

### `GET /api/karigars/{id}` *(Own karigar or jeweller with shared jobs)*

Provides karigar account access, KariKosh trust score, and strictly actor-scoped job history (`karigar`, `kari_kosh`, `jobs` — never leaking other jewellers' jobs).

### `GET /api/karigars/{id}/karikosh` *(Own karigar or jeweller with shared jobs)*

Returns `KariKoshOut` with per-component breakdown (`clean_settlements_pts`, `on_time_pts`, `volume_consistency_pts`, `dispute_penalty_pts`, `explanation`, `loan_readiness`, `recent_jobs`).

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
