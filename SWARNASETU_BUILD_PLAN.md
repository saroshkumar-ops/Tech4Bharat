# SwarnaSetu (स्वर्णसेतु) — Complete Build & Execution Plan

**Hackathon:** Tech4Bharat 2026: GAVS Hackathon (JanAI Mass Entrepreneurship Challenge)  
**Theme:** Theme 2 — JewelTech  
**Problem Statement:** PS 2.2 — *"Gold given to karigars for job-work is tracked on trust, and disputes follow"*  
**Track:** Track 1 — Agentic AI  
**Team:** **Sarosh & Amogh** (2-person team — tasks below are modular and unassigned so either person or a coding agent can pick up any task)  
**Target Deadline:** **December 15, 2026** (Build Window: Dec 11 – Dec 15)

---

## 1. The Problem Statement Brief (Official PS 2.2)

Before looking at any code, here is the **exact problem statement** we are solving so we stay 100% aligned with what the hackathon expects:

> **PS 2.2 (Theme 2 — JewelTech | Track 1: Agentic AI):**  
> *"Gold given to karigars for job-work is tracked on trust, and disputes follow."*

### What the Official Brief States
- **The Core Problem:** Jewellers issue raw gold to artisan goldsmiths (*karigars*) by weight and receive finished pieces back with an agreed wastage (*ghat*). Tracking issue, return, wastage, deadlines, and payments across many karigars and custom orders is manual—causing gold losses, disputes, missed delivery dates, and late payments to artisans.
- **Who Lives With This:** Karigars working from small workshops or home for multiple jewellers at once, and jewellers juggling 10–30 custom orders across many karigars.
- **How It Is Handled Today & What It Costs:** Issues are noted in a notebook or paper slip, wastage is agreed verbally, deadlines are chased by phone, and accounts are squared up only at month end. This leads to unexplained gold losses, broken long-term relationships, missed wedding dates, and artisans waiting weeks to be paid.
- **The 4 Stakeholders in the Picture:** (1) Jewellers & counter staff, (2) Karigars & their helpers, (3) Wedding/occasion customers with fixed dates, and (4) Scrap refiners who recover gold from workshop dust (*hawa*) and filings.
- **What Makes It Hard:** Accuracy has to hold at the level of weight (milligrams, where 0.5g at ~₹8,000/g = ₹4,000), the audit trail must be accepted by **both** parties, and fairness matters most to the karigar who holds less economic power.
- **Mandatory System Boundaries:** Settlements must go to **both parties for approval** (no unilateral AI or jeweller decisions), and **each karigar must have full access to his own account**.
- **The Economic Hook ("Following the Money"):** *"A karigar with a clean record of work delivered looks very different to anyone deciding whether to trust him."* — A verified work ledger unlocks formal credit (like **PM Vishwakarma** / **MUDRA** loans).

### How SwarnaSetu Aligns 100% With Every Requirement
1. **Zero Hardware Cost:** Rural workshops will not buy expensive Bluetooth/IoT scales. Using a regular phone camera (Gemini 2.0 Flash) to read existing digital scales makes adoption instant.
2. **Voice-First & Full Karigar Access:** Many karigars struggle with English forms. Reading contract terms aloud in Kannada/Hindi/Telugu—and giving them their own `/karigar` account view—satisfies both fairness and full account access.
3. **Human-in-the-Loop Settlements (Track 1 & Boundary Compliant):** The AI extracts weights, checks fair wastage policies, and calculates exact balances, but **both the jeweller and the karigar must explicitly approve** before any custody or wage settlement is locked.

---

## 2. What We Are Building (SwarnaSetu)

**SwarnaSetu** is a mobile-first, voice-enabled gold custody and job-work trust ledger with two connected views:
1. **Jeweller Portal:** Issue gold orders via camera scan, track active workshop milestones, reconcile returns down to the milligram, and view karigar reliability.
2. **Karigar Mobile View:** High-contrast, big-button interface where the artisan hears the job terms in their local language, taps/speaks to co-sign, tracks their dues, and builds their **KariKosh Trust Passport**.

### End-to-End Architecture & Workflow Diagram

This diagram shows the complete lifecycle of a single gold job-work order from start to finish—how the **Jeweller**, **Karigar**, **Next.js Frontend**, **FastAPI Backend**, **AI Agents**, and **Database** talk to each other:

```mermaid
flowchart TD
    %% --- STAGE 1: ISSUE & VISION OCR ---
    subgraph S1["1. Gold Issuance & Vision Intake (Jeweller Portal: /jeweller)"]
        J1["Jeweller places raw gold on regular digital scale (54.250g) + handwritten chit"]
        J2["Clicks/Uploads Photo in Next.js PWA (ScaleScanner)"]
        J3["POST /api/jobs/ocr -> Gemini 2.0 Flash Vision Agent"]
        J4["Returns JSON: 54.250g | 22K | Temple Bangles | Notes"]
        J5["Jeweller reviews fields & enters Wastage % (e.g. 3.5%)"]
        J1 --> J2 --> J3 --> J4 --> J5
    end

    %% --- STAGE 2: POLICY & VOICE CONTRACT ---
    subgraph S2["2. Agentic Policy Check & Voice Generation (FastAPI Backend)"]
        B1["POST /api/jobs/issue"]
        B2{"Wastage Policy Agent: Is Ghat within fair craft band?"}
        B3["Flag Outlier Warning (e.g. 12% on Casting -> High Risk)"]
        B4["Green Policy Pass (Casting 1.5-2.5% | Filigree 6-9%)"]
        B5["Voice Agent: Generates Kannada / Hindi / Telugu Audio Summary"]
        B6["DB: Save Job as PENDING_KARIGAR_SIGN + SHA-256 Issue Hash"]
        J5 --> B1 --> B2
        B2 -- "Abnormal" --> B3 --> B5
        B2 -- "Fair Range" --> B4 --> B5
        B5 --> B6
    end

    %% --- STAGE 3: KARIGAR CO-SIGN (HUMAN IN THE LOOP) ---
    subgraph S3["3. Human-in-the-Loop Co-Sign (Karigar Mobile View: /karigar)"]
        K1["Karigar opens simple high-contrast mobile screen"]
        K2["Plays Kannada/Hindi/Telugu Voice Note: '54.250g 22K issued at 3.5% ghat'"]
        K3["Karigar taps big Green Confirm button (or speaks 'Haudu')"]
        K4["POST /api/jobs/{id}/confirm -> Status: IN_PROGRESS"]
        K5["Optional Milestone Updates: Casting -> Setting -> Polishing"]
        B6 --> K1 --> K2 --> K3 --> K4 --> K5
    end

    %% --- STAGE 4: RETURN & ZERO-DRIFT SETTLEMENT ---
    subgraph S4["4. Return, Zero-Drift Math & KariKosh Credit (FastAPI + DB)"]
        R1["Karigar returns Ornament (50.150g) + Scrap/Hawa (2.200g)"]
        R2["POST /api/jobs/{id}/return -> Python Decimal Settlement Engine"]
        R3{"Check: Issued - (Ornament + Scrap + Agreed Ghat) <= 0.005g?"}
        R4["BALANCED (0.000g drift): Clear Wage + Lock SHA-256 Settlement Receipt"]
        R5["DISPUTE FLAGGED (>5mg): Show exact mg deficit + original scale photo"]
        R6["Increment KariKosh Trust Score (PM Vishwakarma / MUDRA Loan Passport)"]
        K5 --> R1 --> R2 --> R3
        R3 -- "Within +/- 5mg" --> R4 --> R6
        R3 -- "Outside +/- 5mg" --> R5
    end
```

#### Plain-English Walkthrough (With Real Numbers)
1. **Issue (`54.250g`):** Jeweller snaps the scale + chit → Gemini reads `54.250g`, `22K`, `Temple Bangles`.
2. **Guardrail (`3.5%` ghat):** Policy Engine checks `3.5%` (~`1.900g` allowed wastage) → passes as fair.
3. **Voice Co-Sign:** Karigar hears the exact weights in Kannada on their phone and taps **Confirm** → both sides now share the same locked record.
4. **Return & Pay:** Karigar brings back `50.150g` finished bangles + `2.200g` scrap dust (`hawa`). Math checks `50.150 + 2.200 + 1.900 = 54.250g` (`0.000g` variance) → wage is cleared immediately and the karigar's **KariKosh Trust Score** goes up.

### End-to-End 5-Step Workflow
1. **Scale & Chit Ingestion:** Jeweller snaps a photo of the digital weighing scale (e.g., `54.250g`) and handwritten order chit.
2. **Milligram-Precision OCR:** **Gemini 2.0 Flash** extracts net weight (`0.001g` precision), purity (`22K`/`18K`), ornament type, and notes—zero manual typing.
3. **Wastage Policy Engine:** Compares the requested wastage against fair craft benchmarks (Casting `1.5–2.5%`, Plain Handcrafted `3–4%`, Filigree/Setting `6–9%`) and flags abnormal terms.
4. **Vernacular Voice Handshake:** Generates an audio summary in **Kannada / Hindi / Telugu** (e.g., *"Lakshmi Jewellers issued 54.250g 22K gold at 3.5% ghat..."*). Karigar co-signs via voice or 1-tap confirmation, creating a SHA-256 hashed job record.
5. **Zero-Drift Return Balancing & KariKosh Score:** On return, exact `Decimal` math verifies:
   `Issued Gold == Finished Ornament + Recovered Scrap/Dust (Hawa) + Agreed Ghat` (within `±5mg` / `0.005g`).
   Once balanced and approved, piece-rate wages are cleared immediately and the karigar's **KariKosh Trust Score** increases.

---

## 3. How We Are Building It (Architecture & Tech Stack)

### Tech Stack (Lean & Fast for a 4-Day Sprint)
- **Frontend:** Next.js 15 (App Router) + TypeScript + Tailwind CSS + Lucide Icons (PWA-ready with local offline queue fallback).
- **Backend:** FastAPI (Python 3.11+) + Pydantic v2 + Python `Decimal` (strictly no `float` for weights or money).
- **AI & Voice:** Google Gemini 2.0 Flash (multimodal vision OCR) + TTS pipeline (Bhashini / `edge-tts` / Web Speech fallback for reliable live demos).
- **Database & Audit:** PostgreSQL (Supabase or local Postgres/SQLite for fast dev) + SHA-256 hash chaining for tamper-evident job receipts.

### Project Structure (`d:\ACAD\hacks\Tech4bharat\`)
```text
Tech4bharat/
├── backend/
│   ├── app/
│   │   ├── main.py                  # FastAPI entry, CORS, healthcheck
│   │   ├── core/
│   │   │   ├── config.py            # Env vars (GEMINI_API_KEY, DB_URL)
│   │   │   └── security.py          # SHA-256 job & settlement hashing
│   │   ├── agents/
│   │   │   ├── vision_agent.py      # Gemini 2.0 Flash scale + chit OCR
│   │   │   ├── wastage_agent.py     # Craft-specific ghat policy checks
│   │   │   ├── voice_agent.py       # Kannada/Hindi/Telugu script + audio
│   │   │   └── settlement_agent.py  # Decimal zero-drift reconciliation
│   │   ├── models/
│   │   │   └── schemas.py           # Pydantic models (Decimal fields)
│   │   ├── db/
│   │   │   └── database.py          # DB models & CRUD helpers
│   │   └── api/
│   │       ├── routes_jobs.py       # /ocr, /issue, /confirm, /return
│   │       └── routes_karigars.py   # /karigars, /karikosh-score
│   ├── tests/
│   │   └── test_reconciliation.py   # Unit tests for 0.001g math
│   └── requirements.txt
└── frontend/
    ├── src/
    │   ├── app/
    │   │   ├── page.tsx             # Role switcher (Jeweller / Karigar)
    │   │   ├── jeweller/page.tsx    # Issue order, live tracker, return form
    │   │   └── karigar/page.tsx     # Audio contract, 1-tap sign, KariKosh
    │   ├── components/
    │   │   ├── ScaleScanner.tsx     # Camera / image upload + OCR preview
    │   │   ├── WastageBadge.tsx     # Green/Amber/Red policy guardrail
    │   │   ├── AudioContract.tsx    # Vernacular audio player + co-sign
    │   │   ├── ReconciliationCard.tsx # Issued vs Returned + Scrap + Ghat
    │   │   └── KariKoshCard.tsx     # Credit readiness & verified history
    │   └── lib/
    │       └── api.ts               # Typed fetch client to FastAPI
    └── package.json
```

### Core API Endpoints
- `POST /api/jobs/ocr` — Accepts scale/chit image(s), returns structured `{ weight_g, purity, craft_type, notes }`.
- `POST /api/jobs/issue` — Runs wastage policy check, generates vernacular audio, creates `PENDING_KARIGAR_SIGN` job + SHA-256 hash.
- `POST /api/jobs/{job_id}/confirm` — Karigar co-signs (tap or voice); moves status to `IN_PROGRESS`.
- `POST /api/jobs/{job_id}/milestone` — Updates stage (`CASTING` → `SETTING` → `POLISHING`) for wedding deadline tracking.
- `POST /api/jobs/{job_id}/return` — Runs `Decimal` reconciliation (`±0.005g` tolerance), logs `BALANCED` or `DISPUTE_FLAGGED`, settles wage, updates KariKosh score.
- `GET /api/karigars/{id}` — Returns artisan ledger history and KariKosh credit readiness score.

---

## 4. Modular Build Tasks (Reference Model for Coding)

Instead of pre-assigning work to specific people, the build is broken down into self-contained **Tasks (A–H)** so either teammate—or an AI coding agent—can pick up any module independently.

### Task A — Backend Foundation, Schemas & Database
- **Scope:** Initialize `backend/` with FastAPI, Pydantic v2 schemas (`Decimal` for all weights/percentages), and database setup (`karigars`, `job_orders`, `ledger_events`).
- **Key Files:** `backend/app/main.py`, `backend/app/core/config.py`, `backend/app/models/schemas.py`, `backend/app/db/database.py`, `backend/requirements.txt`.
- **Done When:** FastAPI server boots cleanly, healthcheck responds `200 OK`, and seed data loads 2–3 sample karigars and active orders.

### Task B — Zero-Drift Reconciliation & SHA-256 Ledger Engine
- **Scope:** Build deterministic Python `Decimal` reconciliation (`Issued == Ornament + Scrap + Agreed Ghat` within `±0.005g` / `5mg`), SHA-256 tamper-evident receipt hashing, and KariKosh Trust Score updates.
- **Key Files:** `backend/app/agents/settlement_agent.py`, `backend/app/core/security.py`, `backend/tests/test_reconciliation.py`.
- **Done When:** `pytest` passes on exact `0.001g` math, balanced returns, deficit flags (`>5mg`), and surplus edge cases.

### Task C — Multimodal Scale & Chit OCR (`vision_agent`)
- **Scope:** Integrate Google Gemini 2.0 Flash to read a photo of a digital weighing scale and/or handwritten order chit and return structured JSON (`weight_grams`, `purity_karat`, `ornament_type`, `notes`).
- **Key Files:** `backend/app/agents/vision_agent.py`, `POST /api/jobs/ocr` in `backend/app/api/routes_jobs.py`.
- **Done When:** Uploading a sample scale photo returns accurate 3-decimal gram weight and purity JSON within ~1.5s.

### Task D — Wastage Policy Engine (`wastage_agent`)
- **Scope:** Implement craft-specific fair *ghat* bands (e.g., Die-Cast `1.5–2.5%`, Plain Handcrafted `3–4%`, Filigree/Stone-Setting `6–9%`) and flag outliers with human-readable warnings before job issuance.
- **Key Files:** `backend/app/agents/wastage_agent.py`.
- **Done When:** Normal terms return a green/valid status; abnormal terms (e.g., `12%` on simple casting) return an outlier warning flag.

### Task E — Vernacular Voice Handshake (`voice_agent`)
- **Scope:** Generate spoken job-contract summaries in **Kannada, Hindi, and Telugu** (via Bhashini / TTS with reliable local fallback) and expose audio playback for the karigar view.
- **Key Files:** `backend/app/agents/voice_agent.py`.
- **Done When:** Issuing a job produces a clear, playable vernacular audio clip summarizing gold weight, purity, and agreed wastage.

### Task F — Core Job & Karigar API Routes
- **Scope:** Wire `/api/jobs/issue`, `/api/jobs/{id}/confirm`, `/api/jobs/{id}/milestone`, `/api/jobs/{id}/return`, and `/api/karigars/{id}` connecting Tasks A–E.
- **Key Files:** `backend/app/api/routes_jobs.py`, `backend/app/api/routes_karigars.py`.
- **Done When:** Full lifecycle (`ISSUE` → `KARIGAR_CONFIRM` → `MILESTONE` → `RETURN_RECONCILE`) works via Swagger UI / `curl`.

### Task G — Frontend Shell & Jeweller Portal
- **Scope:** Initialize `frontend/` (Next.js 15 + TypeScript + Tailwind + Lucide), build the Role Switcher (`/`), API client (`lib/api.ts`), and Jeweller Dashboard (`/jeweller`) with `ScaleScanner`, `WastageBadge`, active order tracker, and `ReconciliationCard`.
- **Key Files:** `frontend/src/app/page.tsx`, `frontend/src/app/jeweller/page.tsx`, `frontend/src/components/ScaleScanner.tsx`, `WastageBadge.tsx`, `ReconciliationCard.tsx`, `frontend/src/lib/api.ts`.
- **Done When:** Jeweller can upload/snap a scale photo, review OCR + wastage guardrail, dispatch a job, and submit return weights.

### Task H — Karigar Mobile View & KariKosh Trust Passport
- **Scope:** Build `/karigar` as a high-contrast, large-button mobile-first screen with `AudioContract` (play vernacular audio + 1-tap/voice confirm) and `KariKoshCard` (verified work history & credit-readiness score).
- **Key Files:** `frontend/src/app/karigar/page.tsx`, `frontend/src/components/AudioContract.tsx`, `frontend/src/components/KariKoshCard.tsx`.
- **Done When:** Karigar can hear the contract in Kannada/Hindi/Telugu, tap to co-sign, and see their KariKosh score update after settlement.

### Task I — Demo Assets, Edge-Case Hardening & Verification
- **Scope:** Prepare realistic test assets (digital scale photos like `54.250g`, handwritten order chits), add offline/TTS fallbacks so the live demo cannot crash, and verify the end-to-end 60-second demo flow.
- **Done When:** Complete demo runs smoothly 3 times in a row without errors, and a backup demo recording is saved.

### Quick Task Mapping Table

| Task | What It Builds | Key Files | Depends On | Done Criteria |
|---|---|---|---|---|
| **Task A** | Backend Foundation, Schemas & DB | `backend/app/main.py`, `schemas.py`, `database.py` | — | FastAPI boots (`200 OK`) & seed data loads |
| **Task B** | Zero-Drift `Decimal` Math & SHA-256 Ledger | `settlement_agent.py`, `security.py`, `test_reconciliation.py` | Task A | `pytest` passes on `0.001g` & `±5mg` edge cases |
| **Task C** | Multimodal Scale & Chit OCR | `vision_agent.py`, `POST /api/jobs/ocr` | Task A | Scale photo returns accurate weight & purity JSON |
| **Task D** | Wastage (*Ghat*) Policy Engine | `wastage_agent.py` | Task A | Fair craft bands pass; abnormal wastage flags warning |
| **Task E** | Vernacular Voice Handshake (KN/HI/TE) | `voice_agent.py` | Task A | Playable Kannada/Hindi/Telugu audio contract |
| **Task F** | Core Job & Karigar API Routes | `routes_jobs.py`, `routes_karigars.py` | Tasks A–E | Full Issue → Confirm → Return lifecycle works via API |
| **Task G** | Frontend Shell & Jeweller Portal | `page.tsx`, `jeweller/page.tsx`, `ScaleScanner.tsx`, `ReconciliationCard.tsx`, `api.ts` | Task F (or mocks) | Jeweller can scan, issue, and reconcile returns |
| **Task H** | Karigar Mobile View & KariKosh UI | `karigar/page.tsx`, `AudioContract.tsx`, `KariKoshCard.tsx` | Task F (or mocks) | Karigar hears audio, co-signs, sees KariKosh score |
| **Task I** | Demo Assets, Fallbacks & Verification | Sample scale/chit photos, fallback guards | Tasks G & H | 60-sec demo runs 3× cleanly + backup video saved |

---

## 5. Target Timeline (Dec 11 – Dec 15)

- **Dec 11 (Day 1):** Complete **Task A** & **Task B** + start **Task G** shell.
- **Dec 12 (Day 2):** Complete **Task C**, **Task D**, **Task E**, and **Task F**; connect **Task G** OCR & issue flow.
- **Dec 13 (Day 3):** Complete **Task H** and full end-to-end integration (Issue → Voice Confirm → Return Reconciliation → KariKosh Score).
- **Dec 14 (Day 4):** Complete **Task I** (demo assets, edge cases, mobile polish, timed demo runs).
- **Dec 15 (Deadline):** Final smoke test, backup video recording, and final submission.

---

## 6. What "Done" Looks Like (60-Second Demo Checklist)
1. **0:00–0:15 (Issue):** Upload/snap scale photo (`54.250g`) + chit → Gemini auto-fills weight, `22K`, `Temple Bangles`.
2. **0:15–0:30 (Guardrail):** Enter `3.5%` wastage → green fair-band badge; test `12%` → red abnormal wastage warning.
3. **0:30–0:45 (Karigar Voice Sign-Off):** Open `/karigar` mobile view → Kannada audio plays terms → tap green **Confirm** → SHA-256 job hash locked.
4. **0:45–1:00 (Zero-Drift Settlement):** Submit return (`50.150g` bangles + `2.200g` scrap + `1.900g` agreed ghat = `54.250g`, `0.000g` variance) → green reconciled badge, wage cleared, **KariKosh Trust Score** increments.
