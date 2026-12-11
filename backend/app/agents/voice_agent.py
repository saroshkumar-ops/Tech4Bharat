"""Vernacular voice handshake for job contracts (Task E).

Turns the terms of a gold issue into a short spoken contract in Kannada, Hindi,
or Telugu. The script is built from fixed templates, never from an LLM, so the
numbers the karigar hears are exactly the numbers stored in the ledger.

Synthesis failure never propagates: callers always get a VoiceContract, and the
frontend falls back to browser speech synthesis when ``audio_url`` is None.
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import logging
from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from enum import StrEnum
from pathlib import Path
from typing import Final, Protocol

from num2words import num2words

logger = logging.getLogger(__name__)

_MILLIGRAM: Final = Decimal("0.001")
_SYNTHESIS_TIMEOUT_S: Final = 8.0
_SPEECH_RATE: Final = "-10%"  # slightly slower than default: clarity over speed


class Language(StrEnum):
    KANNADA = "kn"
    HINDI = "hi"
    TELUGU = "te"


class VoiceEngine(StrEnum):
    EDGE_TTS = "EDGE_TTS"
    BROWSER_TTS = "BROWSER_TTS"


def normalize_language(language: Language | str) -> Language:
    """Accept both API_CONTRACT uppercase ('KN') and lowercase ('kn') codes."""
    if isinstance(language, Language):
        return language
    raw = str(language.value if hasattr(language, "value") else language).strip().lower()
    return Language(raw)


def _parse_purity_int(purity: int | str) -> int:
    """Extract numeric karat from either 22 or '22K'."""
    if isinstance(purity, int):
        return purity
    digits = "".join(ch for ch in str(purity) if ch.isdigit())
    if not digits:
        raise ValueError(f"Invalid purity_karat value: {purity!r}")
    return int(digits)


@dataclass(frozen=True, slots=True)
class ContractTerms:
    """The facts a karigar agrees to. Built by the API layer from the Job row."""

    issued_weight_g: Decimal
    purity_karat: int | str
    wastage_pct: Decimal
    agreed_ghat_g: Decimal
    ornament_type: str | None
    jeweller_name: str
    jeweller_name_local: dict[Language, str] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class VoiceContract:
    language: Language
    script: str
    audio_url: str | None
    engine: VoiceEngine
    script_sha256: str


@dataclass(frozen=True, slots=True)
class _Phrasebook:
    voice: str
    unit_gram: str
    unit_milligram: str
    percent_point: str
    generic_jeweller: str
    generic_ornament: str
    ornaments: dict[str, str]  # keyword in ornament_type -> local noun
    template: str  # {jeweller} {weight} {purity} {ornament} {pct} {ghat}


# Order matters: the first keyword found in ornament_type wins.
_PHRASEBOOK: Final[dict[Language, _Phrasebook]] = {
    Language.KANNADA: _Phrasebook(
        voice="kn-IN-SapnaNeural",
        unit_gram="ಗ್ರಾಂ",
        unit_milligram="ಮಿಲಿಗ್ರಾಂ",
        percent_point="ಪಾಯಿಂಟ್",
        generic_jeweller="ಆಭರಣ ವ್ಯಾಪಾರಿ",
        generic_ornament="ಆಭರಣ",
        ornaments={
            "bangle": "ಬಳೆ",
            "chain": "ಸರ",
            "ring": "ಉಂಗುರ",
            "necklace": "ಹಾರ",
            "earring": "ಓಲೆ",
        },
        template=(
            "{jeweller} ಅವರು ನಿಮಗೆ {weight} {purity} ಕ್ಯಾರೆಟ್ ಚಿನ್ನವನ್ನು "
            "{ornament} ಮಾಡಲು ನೀಡಿದ್ದಾರೆ. ಘಾಟ್ {pct} ಶೇಕಡಾ ಎಂದು ನಿಗದಿಯಾಗಿದೆ, "
            "ಅಂದರೆ {ghat}. ನೀವು ಒಪ್ಪಿದರೆ “ಹೌದು” ಎಂದು ಹೇಳಿ ಅಥವಾ ಹಸಿರು ಬಟನ್ ಒತ್ತಿ."
        ),
    ),
    Language.HINDI: _Phrasebook(
        voice="hi-IN-SwaraNeural",
        unit_gram="ग्राम",
        unit_milligram="मिलीग्राम",
        percent_point="दशमलव",
        generic_jeweller="ज्वैलर",
        generic_ornament="गहना",
        ornaments={
            "bangle": "कंगन",
            "chain": "चेन",
            "ring": "अंगूठी",
            "necklace": "हार",
            "earring": "झुमके",
        },
        template=(
            "{jeweller} ने आपको {weight} {purity} कैरेट सोना {ornament} बनाने के "
            "लिए दिया है। घाट {pct} प्रतिशत तय हुआ है, यानी {ghat}। अगर आप सहमत "
            "हैं, तो “हाँ” बोलें या हरा बटन दबाएँ।"
        ),
    ),
    Language.TELUGU: _Phrasebook(
        voice="te-IN-ShrutiNeural",
        unit_gram="గ్రాములు",
        unit_milligram="మిల్లీగ్రాములు",
        percent_point="పాయింట్",
        generic_jeweller="నగల వ్యాపారి",
        generic_ornament="ఆభరణం",
        ornaments={
            "bangle": "గాజులు",
            "chain": "గొలుసు",
            "ring": "ఉంగరం",
            "necklace": "హారం",
            "earring": "కమ్మలు",
        },
        template=(
            "{jeweller} మీకు {weight} {purity} క్యారెట్ బంగారాన్ని {ornament} "
            "చేయడానికి ఇచ్చారు. ఘాట్ {pct} శాతం అని నిర్ణయించారు, అంటే {ghat}. "
            "మీరు అంగీకరిస్తే “అవును” అనండి లేదా ఆకుపచ్చ బటన్ నొక్కండి."
        ),
    ),
}


class Synthesizer(Protocol):
    async def synthesize(self, text: str, voice: str, out_path: Path) -> None: ...


class EdgeTtsSynthesizer:
    """Neural TTS via the ``edge-tts`` package. Needs network access."""

    async def synthesize(self, text: str, voice: str, out_path: Path) -> None:
        import edge_tts  # imported lazily so the module loads without the package

        partial = out_path.with_suffix(".part")
        await edge_tts.Communicate(text, voice, rate=_SPEECH_RATE).save(str(partial))
        partial.replace(out_path)  # atomic: a cache hit is never a half-written file


# --- pure helpers ----------------------------------------------------------


def split_grams(weight: Decimal) -> tuple[int, int]:
    """54.250 -> (54, 250). Rounds half-up to the nearest milligram."""
    milligrams = int(weight.quantize(_MILLIGRAM, rounding=ROUND_HALF_UP) * 1000)
    return divmod(milligrams, 1000)


def _say_number(value: int, language: Language) -> str:
    # Uses num2words when supported for the target Indic language, falling back
    # cleanly to ASCII digits (which edge-tts neural voices also read naturally).
    try:
        return num2words(value, lang=language.value)
    except (NotImplementedError, OverflowError):
        return str(value)


def _say_weight(weight: Decimal, book: _Phrasebook, language: Language) -> str:
    grams, milligrams = split_grams(weight)
    parts = [f"{_say_number(grams, language)} {book.unit_gram}"]
    if milligrams:
        parts.append(f"{_say_number(milligrams, language)} {book.unit_milligram}")
    return " ".join(parts)


def _say_percent(pct: Decimal, book: _Phrasebook, language: Language) -> str:
    whole, _, fraction = f"{pct.normalize():f}".partition(".")
    spoken = _say_number(int(whole), language)
    if fraction:
        digits = " ".join(_say_number(int(d), language) for d in fraction)
        spoken = f"{spoken} {book.percent_point} {digits}"
    return spoken


def _local_ornament(ornament_type: str | None, book: _Phrasebook) -> str:
    lowered = (ornament_type or "").lower()
    return next(
        (noun for keyword, noun in book.ornaments.items() if keyword in lowered),
        book.generic_ornament,
    )


def build_script(terms: ContractTerms, language: Language | str) -> str:
    """Deterministic spoken contract. Same terms in, same words out."""
    lang = normalize_language(language)
    book = _PHRASEBOOK[lang]
    purity_num = _parse_purity_int(terms.purity_karat)
    return book.template.format(
        jeweller=terms.jeweller_name_local.get(lang, book.generic_jeweller),
        weight=_say_weight(terms.issued_weight_g, book, lang),
        purity=_say_number(purity_num, lang),
        ornament=_local_ornament(terms.ornament_type, book),
        pct=_say_percent(terms.wastage_pct, book, lang),
        ghat=_say_weight(terms.agreed_ghat_g, book, lang),
    )


# --- agent -----------------------------------------------------------------


class VoiceAgent:
    def __init__(
        self,
        media_dir: Path,
        synthesizer: Synthesizer | None = None,
        url_prefix: str = "/media/voice",
        timeout_s: float = _SYNTHESIS_TIMEOUT_S,
    ) -> None:
        self._voice_dir = media_dir / "voice"
        self._voice_dir.mkdir(parents=True, exist_ok=True)
        self._synthesizer = synthesizer or EdgeTtsSynthesizer()
        self._url_prefix = url_prefix.rstrip("/")
        self._timeout_s = timeout_s

    async def contract_for(self, terms: ContractTerms, language: Language | str) -> VoiceContract:
        lang = normalize_language(language)
        script = build_script(terms, lang)
        voice = _PHRASEBOOK[lang].voice
        digest = hashlib.sha256(f"{voice}|{script}".encode()).hexdigest()
        cache_path = self._voice_dir / f"{digest[:16]}.mp3"

        if not cache_path.exists():
            try:
                await asyncio.wait_for(
                    self._synthesizer.synthesize(script, voice, cache_path),
                    timeout=self._timeout_s,
                )
            except Exception:  # noqa: BLE001 - boundary: any TTS failure must degrade, not crash
                logger.warning("TTS failed for %s; using browser fallback", lang, exc_info=True)
                return VoiceContract(lang, script, None, VoiceEngine.BROWSER_TTS, digest)

        return VoiceContract(
            language=lang,
            script=script,
            audio_url=f"{self._url_prefix}/{cache_path.name}",
            engine=VoiceEngine.EDGE_TTS,
            script_sha256=digest,
        )


# --- demo prewarm ----------------------------------------------------------


async def _prewarm(media_dir: Path) -> None:
    agent = VoiceAgent(media_dir)
    demo = ContractTerms(
        issued_weight_g=Decimal("54.250"),
        purity_karat="22K",
        wastage_pct=Decimal("3.50"),
        agreed_ghat_g=Decimal("1.899"),
        ornament_type="Temple Bangles",
        jeweller_name="Lakshmi Jewellers",
    )
    for language in Language:
        contract = await agent.contract_for(demo, language)
        print(f"{language}: {contract.engine} {contract.audio_url or '(text only)'}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Pre-render the demo voice clips.")
    parser.add_argument("--prewarm", action="store_true", required=True)
    parser.add_argument("--media-dir", type=Path, default=Path("media"))
    args = parser.parse_args()
    asyncio.run(_prewarm(args.media_dir))
