# SwarnaSetu (स्वर्णसेतु)

**Voice-First Gold Custody & Job-Work Trust Ledger for Goldsmiths**

- **Hackathon:** Tech4Bharat 2026: GAVS Hackathon (JanAI Mass Entrepreneurship Challenge)
- **Theme:** Theme 2 — JewelTech
- **Problem Statement:** PS 2.2 — *"Gold given to karigars for job-work is tracked on trust, and disputes follow"*
- **Track:** Track 1 — Agentic AI
- **Team:** **thenewchapter** (Sarosh, Amogh, Shrihari and Sudhanva)

---

## Running Locally

### 1. Backend (FastAPI + Voice + Tests)
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate  |  macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt

# Pre-render Kannada, Hindi, and Telugu demo audio clips
python -m app.agents.voice_agent --prewarm --media-dir media

# Run all backend tests
pytest tests -v

# Start FastAPI server
uvicorn app.main:app --reload --port 8000
```

### 2. Frontend (Next.js 15)
```bash
cd frontend
cp .env.example .env.local
npm install
npm test
npm run dev
```
Open `http://localhost:3000`:
- **Mock vs. Live Mode:** Set `NEXT_PUBLIC_API_MODE=mock` in `frontend/.env.local` (or append `?mode=mock` / `?mode=live` to any URL) to run the full end-to-end flow without the backend.
- **Demo Identity (No Auth):** Authentication is intentionally out of scope for the hackathon. Pick **Open Counter Ledger** (`/jeweller`) or select any seeded karigar (`/karigar`) from the role switcher.

### 3. Testing on a Phone (HTTPS Required for Mic & Camera)
Browser `SpeechRecognition` and `getUserMedia` require a secure context on LAN/mobile devices:
```bash
cd frontend
npx next dev --experimental-https
# Or expose localhost:3000 with a tunnel (e.g. cloudflared tunnel --url http://localhost:3000)
```

---

## Reference Docs in This Repo
- [SWARNASETU_BUILD_PLAN.md](./SWARNASETU_BUILD_PLAN.md) — Core roadmap, architecture diagram, and modular tasks (`Task A`–`Task I`).
- [docs/API_CONTRACT.md](./docs/API_CONTRACT.md) — Request/response schemas and decimal string conventions.
- [SWARNASETU_AGENTIC_AI_IMPLEMENTATION_GUIDE.md](./SWARNASETU_AGENTIC_AI_IMPLEMENTATION_GUIDE.md) — Deferred P1 Agentic AI specification & readiness rules.
- [SwarnaSetu_PitchDeck.pdf](./SwarnaSetu_PitchDeck.pdf) — Hackathon pitch deck.
- [problem_explanation_xi687i46xt.pdf](./problem_explanation_xi687i46xt.pdf) — Official PS 2.2 problem brief.
