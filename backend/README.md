# SwarnaSetu Backend — Task A Foundation

FastAPI + Pydantic v2 + SQLAlchemy 2.0 foundation for **SwarnaSetu**, a voice-first gold custody and job-work trust ledger with zero-drift `Decimal` accounting and SHA-256 hash-chained audit events.

## Quick Start (Windows / macOS / Linux)

```bash
cd backend
python -m pip install -r requirements.txt
copy .env.example .env   # On Linux/macOS: cp .env.example .env
uvicorn app.main:app --reload
```

Verify healthcheck:

```bash
curl http://127.0.0.1:8000/api/health
```

Run seed script manually (idempotent):

```bash
python -m app.db.seed
```

Run tests:

```bash
pytest -v
```

### Swapping to PostgreSQL

Set `DATABASE_URL` in `.env` (or environment):

```env
DATABASE_URL=postgresql+psycopg2://user:password@localhost:5432/swarnasetu
```

### Auto-Seeding Behavior

- When `AUTO_SEED` is omitted, it defaults to `True` for `ENV != "production"` and `False` when `ENV=production` so demo data never contaminates a production database.
- Set `AUTO_SEED=true` or `AUTO_SEED=false` explicitly to override this default.
- On SQLite startup, `init_db()` automatically adds `return_revision` to pre-existing `job_orders` tables if missing (or you can delete and recreate local `swarnasetu.db`).

---

## Precision & Rounding Rule (Zero-Drift Accounting)

- **No `float` anywhere:** Weights, percentages, and money use Python `Decimal` exclusively.
- **Database storage (`DecimalStr`):** SQLite `Numeric` silently coerces values through `float`, so all weight (`3 dp`), percentage (`2 dp`), and monetary (`2 dp`) columns use a custom `DecimalStr` SQLAlchemy `TypeDecorator` that stores canonical fixed-scale strings and restores exact `Decimal` objects on read.
- **API JSON serialization:** All `Decimal` fields serialize as JSON **strings** (e.g. `"54.250"`, `"1.899"`, `"4500.00"`), and Pydantic validators reject Python `float` inputs and negative weights.
- **Consistent Ghat Rounding (`ROUND_HALF_EVEN`):**
  `agreed_ghat_g = ((issued_weight_g * agreed_ghat_pct) / Decimal("100")).quantize(Decimal("0.001"), rounding=ROUND_HALF_EVEN)`
  - For the primary demo order (`54.250g` at `3.50%`), exact product is `1.89875g`, which rounds consistently to **`1.899g`** (rather than the narrative approximation `1.900g` in the high-level plan).
- **Settlement tolerance:** `SETTLEMENT_TOLERANCE_G = Decimal("0.005")` (±5 mg).

---

## Settlement & Ledger (Task B)

- **Zero-Drift Reconciliation (`app/agents/settlement_agent.py`):**
  - Identity: `variance_g = issued_g - (ornament_g + scrap_g + agreed_ghat_g)`, evaluated in both `Decimal` (3 dp) and integer milligrams (`|variance_mg| <= tolerance_mg`).
  - Sign convention: `variance_g > 0` indicates an unaccounted **deficit** (`DEFICIT`); `variance_g < 0` indicates a **surplus** (`SURPLUS`).
  - Returns exceeding issued gold by more than `5%` (`ornament_g + scrap_g > issued_g * 1.05`), negative values, or non-`Decimal` inputs raise `SettlementInputError`.
  - `ghat_fairness_note()` provides neutral transparency whenever actual gold loss differs from the agreed ghat.
- **Dual-Party Approval State Machine:**
  - `transition(current_status, action)` enforces the pure lifecycle table and raises `InvalidTransition` on illegal steps.
  - `apply_approval(job_state, party, now)` records `"jeweller"` or `"karigar"` timestamps; `SETTLED` is reachable **only** when both approvals are present (either on a `BALANCED` return or knowingly accepting a flagged variance).
- **Tamper-Evident SHA-256 Ledger (`app/core/security.py`):**
  - `canonical_json()` produces sorted-key, whitespace-free JSON with 3-dp Decimal strings and UTC ISO-8601 timestamps.
  - `compute_issue_hash()`, `compute_event_hash()`, `compute_settlement_hash()`, `append_event()`, and `verify_chain()` detect payload edits, reordering, deletion, or forged insertion with exact `first_broken_index`.
  - Run the live tamper-detection demo via:
    ```bash
    python -m app.core.security
    ```
- **KariKosh Trust Score:**
  - `compute_kari_kosh_score()` scores `0–100` across clean settlements (`50`), on-time delivery (`25`), and gold volume/consistency (`25`), mapping to `BUILDING` (`<50`), `GOOD` (`50–79`), and `EXCELLENT` (`>=80`).
  - Flagged disputes alone do **not** penalize the karigar; only `disputes_resolved_against_karigar` reduces the score (`-12` pts each).

---

## Agent-Readiness Notes

- **Intended Read-Only / Advisory Agent Tools:**
  - `reconcile()` (`app/agents/settlement_agent.py`) — pure `Decimal` reconciliation usable for both authoritative return checks and non-mutating what-if simulations; resolves `SETTLEMENT_TOLERANCE_G` at call time when `tolerance_g=None`.
  - `check_wastage()` (`app/agents/wastage_agent.py`) — advisory-only wastage check returning structured `WastageCheck` with `policy_version`.
- **Domain Mutations (NOT Agent Tools):**
  - `transition()`, `register_return()`, and `apply_approval()` (`app/agents/settlement_agent.py`) mutate custody/settlement lifecycle state and are **never** exposed to an LLM/agent.
- **Hard Guardrail:** Any future agentic orchestrator is strictly advisory and **never** receives `approve`, `settle`, wage-update, ghat-change, or trust-score mutation capability. Binding approvals require both authenticated human parties on the current `return_revision`.

---

## Vision OCR (Task C)

The Vision OCR service (`app/agents/vision_agent.py`, `VISION_PROMPT_VERSION = "2026.12.1-vision"`) extracts **unconfirmed candidate fields** from digital scale photos (`read_scale`), handwritten/printed order chits (`read_chit`), and combined issue intake (`extract_issue_candidates`). Humans must always confirm before issuing or settling gold (`requires_human_confirmation = True`).

### What Is Extracted & Unit Normalization
- **Scale (`read_scale`):** `displayed_value`, `unit_as_shown` (`g`, `kg`, `mg`, `ct`, `tola`, `oz`), `raw_display_text`, `ambiguity_flags`, normalized 3-dp `weight_grams`, and `precision_warning`.
  - Conversion constants (`Decimal` only): `kg = 1000`, `mg = 0.001`, `ct = 0.2`, `tola = 11.6638038` (180 troy grains), `oz = 31.1034768` (troy ounce). Unknown/missing units are flagged (`UNKNOWN_UNIT`) instead of guessed.
- **Chit (`read_chit`):** `purity_karat` (validated against `{24, 22, 18, 14}` without coercing non-standard karats), `ornament_type`, optional `weight_grams`, `requested_ghat_pct`, `piece_rate_wage`, `due_date`, `karigar_name`, and inert plain-text `notes`.
- **Combined (`extract_issue_candidates`):** Reuses `OcrResult` (when core candidate fields exist), populates `suggested_craft_type` via `suggest_craft_type()`, flags scale-vs-chit weight disagreements `> 0.005g` as `CONFLICT` (without picking a winner), and attaches SHA-256 `evidence_digest` metadata.

### Failure Codes & Configuration
- **Typed `failure_code` values:** `TIMEOUT`, `PROVIDER_ERROR`, `MALFORMED_OUTPUT`, `INVALID_IMAGE`, `UNSUPPORTED_MIME`, `IMAGE_TOO_LARGE`.
- **Config keys:** `GEMINI_API_KEY`, `GEMINI_MODEL_ID` (default `"gemini-2.5-flash"`), `VISION_TIMEOUT_S` (default `10.0`), `VISION_MAX_IMAGE_MB` (default `8`), `UPLOADS_DIR` (default `"uploads"`).
- **Image handling:** Sniffs JPEG/PNG/WEBP magic bytes before calling any provider; optionally applies EXIF transpose + downscale to max `2048px` when Pillow is available (skips gracefully otherwise).

### Honest Limitations
- **Display glare & partial digits:** Reflective LED/LCD scale displays or cropped units can cause `SCALE_UNREADABLE` or misread digits.
- **Handwriting variance:** Regional scripts, crossed-out numbers, and informal abbreviations on chits require manual verification.
- **Tare vs net ambiguity:** A single photo cannot prove whether the scale was tared with a container or tray.
- **Three decimal places != scale accuracy:** `0.001g` formatting reflects display/math precision, not calibration accuracy of a shop scale.
- **No optical purity assay:** A photo cannot establish gold karat (`22K` vs `18K`); purity must come from explicit chit/human entry.
- **Model confidence is not calibrated accuracy:** Any confidence hint on `OcrResult` is an uncalibrated indicator only.

---

## Wastage Policy (Task D)

The Wastage (Ghat) Policy Engine (`app/agents/wastage_agent.py`, `POLICY_VERSION = "2026.12.1-indicative"`) is **strictly advisory**: it informs both parties before gold issuance without blocking jobs or overriding human approval. Every `WastageCheck` carries `policy_version` (and includes it in `params`) for audit provenance.

### Indicative Fair Ghat Bands

| `CraftType` | Fair Band (% of issued weight) |
|---|---|
| `CASTING` | `1.50% – 2.50%` |
| `PLAIN_HANDCRAFTED` | `3.00% – 4.00%` |
| `FILIGREE` | `6.00% – 9.00%` |
| `STONE_SETTING` | `6.00% – 9.00%` |

*(Note: These bands are indicative benchmarks from the PS 2.2 brief—not validated industry or legal standards—and must be field-validated with working karigars and jewellers.)*

### AMBER / RED Margin Rule

- **`GREEN`:** `band_min <= ghat_pct <= band_max` (`party_at_risk = "NONE"`).
- **`AMBER`:** Outside the band, within `max(1.50 percentage points, 25% of nearest band edge)`.
- **`RED`:** Beyond the `AMBER` margin, or at `0.00%` (`requires_acknowledgement = True`).

### Fairness Rationale (Two-Sided Risk)

- **Above Band (`party_at_risk = "JEWELLER"`):** Excessively high wastage risks unexplained gold loss to the jeweller.
- **Below Band or `0%` (`party_at_risk = "KARIGAR"`):** Excessively low wastage forces the karigar (the economically weaker party) to absorb real workshop gold loss out of pocket. Flagging both directions protects both sides transparently.

---

## Supported Job Statuses & Milestones

| Enum | Values |
|---|---|
| `JobStatus` | `PENDING_KARIGAR_SIGN`, `IN_PROGRESS`, `RETURN_SUBMITTED`, `PENDING_SETTLEMENT_APPROVAL`, `SETTLED`, `DISPUTE_FLAGGED` |
| `Milestone` | `ISSUED`, `CASTING`, `SETTING`, `POLISHING`, `READY` |
| `CraftType` | `CASTING`, `PLAIN_HANDCRAFTED`, `FILIGREE`, `STONE_SETTING` |
| `Language` | `KN`, `HI`, `TE` |
| `WastageStatus` | `GREEN`, `AMBER`, `RED` |
| `LedgerEventType` | `JOB_ISSUED`, `KARIGAR_CONFIRMED`, `MILESTONE_UPDATED`, `RETURN_SUBMITTED`, `JEWELLER_APPROVED`, `KARIGAR_APPROVED`, `SETTLED`, `DISPUTE_FLAGGED` |

---

## Demo Authentication & Accounts (Task F)

- **Auth model (honesty note):** `POST /api/auth/demo-login` exchanges `{role, id}` for an HMAC-SHA256 signed Bearer token (`AUTH_SECRET`, configurable TTL via `AUTH_TOKEN_TTL_S`). **This is demo-only role authentication** for hackathon walkthroughs—there are no passwords, OTPs, or external identity providers, and it must not be mistaken for production authentication.
- **Production fail-fast:** If `ENV=production` and `AUTH_SECRET` is unset, startup refuses to boot (`RuntimeError`). In development, an ephemeral secret is generated per boot with a logged warning.
- **Server-derived identity:** Every `/api/jobs*` and `/api/karigars*` route extracts `Actor(role, id)` from the `Authorization: Bearer` token via `get_actor`—never trusting a client-supplied `party` field.
- **Cross-tenant scoping:** Cross-job or unrelated-karigar lookups return `404 Not Found` (preventing ID enumeration); wrong-role routes (`/issue`, `/return`, `GET /api/karigars`) return `403 Forbidden`.
- **Seeded Demo Accounts:**
  - Jeweller `1`: **Lakshmi Jewellers** (`{"role": "jeweller", "id": 1}`)
  - Karigar `1`: **Ramesh** (`KN`, `{"role": "karigar", "id": 1}`)
  - Karigar `2`: **Imran** (`HI`, `{"role": "karigar", "id": 2}`)
  - Karigar `3`: **Venkat** (`TE`, `{"role": "karigar", "id": 3}`)

---

## Service Layer Functions (Future Agent Tool Backing)

All business logic lives in HTTP-free modules (`app/services/job_service.py`, `app/services/karigar_service.py`) accepting `(db, actor, ...)`:

| Function | Mode | Description |
|---|---|---|
| `get_job_snapshot(db, actor, job_id)` / `get_job_for_actor(...)` | **Read-Only** | Scoped single `JobOut` fetch (`get_job_snapshot` tool) |
| `list_jobs_for_actor(db, actor, *, status=None, karigar_id=None)` | **Read-Only** | Scoped job listing |
| `get_job_ledger(db, actor, job_id)` | **Read-Only** | Job events + live `verify_chain()` result |
| `preview_reconciliation(db, actor, job_id, req, *, gold_rate_per_g=None)` | **Read-Only** | What-if `reconcile()` with zero DB mutations |
| `list_karigars_for_actor(db, actor)` | **Read-Only** | Jeweller's karigar roster |
| `get_karigar_profile(db, actor, karigar_id)` | **Read-Only** | Scoped karigar profile + visible jobs |
| `get_karikosh_breakdown(db, actor, karigar_id)` | **Read-Only** | Live KariKosh component breakdown |
| `get_karigar_ledger(db, actor, karigar_id)` | **Read-Only** | Scoped historical ledger events |
| `extract_ocr_candidates_for_actor(*, actor, ...)` | **Stateless + Evidence File** | Validates upload, saves SHA-256 file, runs `extract_issue_candidates` (no DB writes) |
| `issue_job(db, actor, req, *, now=None)` | **Mutating (Atomic)** | Wastage check (409 on unacked RED) + job create + `JOB_ISSUED` |
| `confirm_job(db, actor, job_id, req, *, now=None)` | **Mutating (Atomic)** | Idempotent karigar co-sign -> `IN_PROGRESS` |
| `advance_milestone(db, actor, job_id, req, *, now=None)` | **Mutating (Atomic)** | Forward-only milestone advancement while `IN_PROGRESS` |
| `submit_return(db, actor, job_id, req, *, now=None, ...)` | **Mutating (Atomic)** | `register_return` + `reconcile` + `RETURN_SUBMITTED` (+ `DISPUTE_FLAGGED`) |
| `approve_settlement(db, actor, job_id, req, *, now=None)` | **Mutating (Atomic)** | Server-derived party approval; dual approval settles, marks wage cleared, updates KariKosh once |

---

## Endpoints Status

See [docs/API_CONTRACT.md](../docs/API_CONTRACT.md) for full request/response schemas and demo JSON payloads:

| Method | Path | Who May Call | Status |
|---|---|---|---|
| `GET` | `/api/health` | Public | **Implemented** |
| `POST` | `/api/auth/demo-login` | Public (demo selector) | **Implemented** |
| `POST` | `/api/jobs/ocr` | Jeweller only | **Implemented** |
| `POST` | `/api/jobs/issue` | Jeweller only | **Implemented** |
| `POST` | `/api/jobs/{id}/confirm` | Job's Karigar only | **Implemented** |
| `POST` | `/api/jobs/{id}/milestone` | Job's Karigar only | **Implemented** |
| `POST` | `/api/jobs/{id}/return` | Job's Jeweller only | **Implemented** |
| `POST` | `/api/jobs/{id}/reconcile-preview` | Job's Jeweller or Karigar (read-only) | **Implemented** |
| `POST` | `/api/jobs/{id}/approve` | Job's Jeweller & Karigar | **Implemented** |
| `GET` | `/api/jobs` | Authenticated actor (scoped) | **Implemented** |
| `GET` | `/api/jobs/{id}` | Job's Jeweller or Karigar | **Implemented** |
| `GET` | `/api/jobs/{id}/ledger` | Job's Jeweller or Karigar | **Implemented** |
| `GET` | `/api/jobs/{id}/voice` | Job's Jeweller or Karigar | **Implemented** |
| `POST` | `/api/jobs/{id}/evidence` | Job's Jeweller or Karigar | **Implemented** |
| `POST` | `/api/jobs/{id}/investigate` | Job's Jeweller or Karigar | **Implemented** |
| `GET` | `/api/jobs/{id}/agent-runs` | Job's Jeweller or Karigar | **Implemented** |
| `POST` | `/api/wastage/check` | Public (stateless read-only) | **Implemented** |
| `GET` | `/media/...` | Public static mount (`MEDIA_DIR`) | **Implemented** |
| `GET` | `/api/karigars` | Jeweller only (shared jobs) | **Implemented** |
| `GET` | `/api/karigars/{id}` | Own Karigar or Jeweller with shared jobs | **Implemented** |
| `GET` | `/api/karigars/{id}/karikosh` | Own Karigar or Jeweller with shared jobs | **Implemented** |
| `GET` | `/api/karigars/{id}/ledger` | Own Karigar or Jeweller (scoped events) | **Implemented** |
