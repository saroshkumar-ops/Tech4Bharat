"""Optional real-Gemini Vision smoke test (NOT collected by pytest by default).

Run manually only when GEMINI_API_KEY is set and real test photos exist in
``backend/tests/fixtures/real/``:

    cd backend
    python -m pytest tests/smoke_vision_real.py -s
"""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from app.agents.vision_agent import GeminiVisionProvider, read_chit, read_scale
from app.core.config import settings

FIXTURES_DIR = Path(__file__).parent / "fixtures" / "real"


def _guess_mime(path: Path) -> str:
    ext = path.suffix.lower()
    if ext in (".jpg", ".jpeg"):
        return "image/jpeg"
    if ext == ".png":
        return "image/png"
    if ext == ".webp":
        return "image/webp"
    return "image/jpeg"


@pytest.mark.skipif(
    not (settings.GEMINI_API_KEY or os.getenv("GEMINI_API_KEY")),
    reason="GEMINI_API_KEY not set in env or .env",
)
def test_real_gemini_vision_smoke() -> None:
    """Run GeminiVisionProvider against real photos in tests/fixtures/real/ if present."""
    if not FIXTURES_DIR.exists():
        pytest.skip(f"Fixtures directory does not exist: {FIXTURES_DIR}")

    images = sorted(
        p for p in FIXTURES_DIR.iterdir() if p.is_file() and p.suffix.lower() in {".jpg", ".jpeg", ".png", ".webp"}
    )
    if not images:
        pytest.skip(f"No images found in {FIXTURES_DIR}")

    provider = GeminiVisionProvider(
        api_key=os.getenv("GEMINI_API_KEY") or settings.GEMINI_API_KEY,
        model_id=os.getenv("GEMINI_MODEL_ID") or settings.GEMINI_MODEL_ID,
    )
    for img_path in images:
        raw = img_path.read_bytes()
        mime = _guess_mime(img_path)
        if "chit" in img_path.stem.lower():
            result = read_chit(raw, mime, provider=provider)
        else:
            result = read_scale(raw, mime, provider=provider)
        print(f"[{img_path.name}] -> {result.model_dump_json(indent=2)}")
        assert result.evidence_digest is not None
