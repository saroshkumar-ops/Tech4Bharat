"""Unit tests for the vernacular voice agent (Task E)."""

from __future__ import annotations

import asyncio
from decimal import Decimal
from pathlib import Path

from app.agents.voice_agent import (
    _PHRASEBOOK,
    ContractTerms,
    Language,
    VoiceAgent,
    VoiceEngine,
    _say_percent,
    _say_weight,
    build_script,
    normalize_language,
    split_grams,
)


def _demo_terms(*, ornament_type: str | None = "Temple Bangles") -> ContractTerms:
    return ContractTerms(
        issued_weight_g=Decimal("54.250"),
        purity_karat="22K",
        wastage_pct=Decimal("3.50"),
        agreed_ghat_g=Decimal("1.899"),
        ornament_type=ornament_type,
        jeweller_name="Lakshmi Jewellers",
    )


class _RecordingSynthesizer:
    def __init__(self) -> None:
        self.calls: int = 0

    async def synthesize(self, text: str, voice: str, out_path: Path) -> None:
        self.calls += 1
        out_path.write_bytes(b"ID3-FAKE-MP3")


class _FailingSynthesizer:
    async def synthesize(self, text: str, voice: str, out_path: Path) -> None:
        raise RuntimeError("network unreachable")


class _SlowSynthesizer:
    async def synthesize(self, text: str, voice: str, out_path: Path) -> None:
        await asyncio.sleep(0.25)


def test_split_grams_precision_and_rounding() -> None:
    assert split_grams(Decimal("54.250")) == (54, 250)
    assert split_grams(Decimal("0.001")) == (0, 1)
    assert split_grams(Decimal("1.0005")) == (1, 1)


def test_normalize_language_accepts_api_contract_uppercase() -> None:
    assert normalize_language("KN") is Language.KANNADA
    assert normalize_language("HI") is Language.HINDI
    assert normalize_language("TE") is Language.TELUGU
    assert normalize_language(Language.KANNADA) is Language.KANNADA


def test_build_script_deterministic_across_languages() -> None:
    terms = _demo_terms()
    for language in Language:
        book = _PHRASEBOOK[language]
        first = build_script(terms, language)
        second = build_script(terms, language)
        assert first == second
        assert _say_weight(terms.issued_weight_g, book, language) in first
        assert _say_weight(terms.agreed_ghat_g, book, language) in first


def test_unknown_ornament_and_missing_i18n_fallbacks() -> None:
    terms = _demo_terms(ornament_type="Silver Anklet")
    for language in Language:
        book = _PHRASEBOOK[language]
        script = build_script(terms, language)
        assert book.generic_ornament in script
        assert book.generic_jeweller in script


def test_say_percent_no_scientific_notation() -> None:
    for language in Language:
        book = _PHRASEBOOK[language]
        for pct in (Decimal("3.50"), Decimal("12"), Decimal("12.00")):
            spoken = _say_percent(pct, book, language)
            assert spoken
            assert "E+" not in spoken
            assert "e+" not in spoken


def test_voice_agent_caches_synthesized_audio(tmp_path: Path) -> None:
    synth = _RecordingSynthesizer()
    agent = VoiceAgent(media_dir=tmp_path, synthesizer=synth)
    terms = _demo_terms()

    first = asyncio.run(agent.contract_for(terms, "KN"))
    second = asyncio.run(agent.contract_for(terms, Language.KANNADA))

    assert first.engine is VoiceEngine.EDGE_TTS
    assert first.audio_url is not None
    assert first.audio_url.startswith("/media/voice/")
    assert second == first
    assert synth.calls == 1


def test_voice_agent_degrades_on_error(tmp_path: Path) -> None:
    agent = VoiceAgent(media_dir=tmp_path, synthesizer=_FailingSynthesizer())
    contract = asyncio.run(agent.contract_for(_demo_terms(), Language.HINDI))

    assert contract.engine is VoiceEngine.BROWSER_TTS
    assert contract.audio_url is None
    assert contract.script


def test_voice_agent_degrades_on_timeout(tmp_path: Path) -> None:
    agent = VoiceAgent(media_dir=tmp_path, synthesizer=_SlowSynthesizer(), timeout_s=0.01)
    contract = asyncio.run(agent.contract_for(_demo_terms(), Language.TELUGU))

    assert contract.engine is VoiceEngine.BROWSER_TTS
    assert contract.audio_url is None
    assert contract.script
