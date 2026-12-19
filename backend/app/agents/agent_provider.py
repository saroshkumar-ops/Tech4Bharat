"""Provider abstractions for the Phase 2 Assurance Agent (deterministic, Gemini, and Fake)."""

from __future__ import annotations

import json
import logging
from collections.abc import Sequence
from decimal import Decimal
from typing import Any, Protocol

from app.agents.agent_schemas import (
    AgentDecision,
    AgentHypothesis,
    AgentNextAction,
)
from app.core.config import settings

logger = logging.getLogger(__name__)


class AgentProviderTimeoutError(TimeoutError):
    """Raised when an AgentProvider exceeds its step timeout."""


class AgentProviderTransientError(RuntimeError):
    """Raised on transient provider errors safe for a single bounded retry."""


class AgentProviderError(RuntimeError):
    """Raised on non-transient provider configuration or output errors."""


class AgentProvider(Protocol):
    """Protocol for Phase 2 reasoning providers choosing the next allowlisted tool or terminal advisory."""

    model_id: str

    def choose_action(
        self,
        observations: list[dict[str, Any]],
        allowed_tools: list[str],
        *,
        step: int,
        timeout_s: float,
    ) -> AgentDecision: ...


class FakeAgentProvider:
    """Deterministic scripted provider for offline unit & orchestration tests."""

    def __init__(
        self,
        scripted: Sequence[AgentDecision | Exception],
        *,
        model_id: str = "fake-assurance-v1",
    ) -> None:
        self._items = list(scripted)
        self._idx = 0
        self.model_id = model_id
        self.seen_observations: list[list[dict[str, Any]]] = []

    def choose_action(
        self,
        observations: list[dict[str, Any]],
        allowed_tools: list[str],
        *,
        step: int,
        timeout_s: float,
    ) -> AgentDecision:
        self.seen_observations.append(list(observations))
        if self._idx >= len(self._items):
            raise AgentProviderError("FakeAgentProvider exhausted scripted decisions.")
        item = self._items[self._idx]
        self._idx += 1
        if isinstance(item, Exception):
            raise item
        return item


class RuleBasedAssuranceProvider:
    """Observation-driven deterministic policy engine used when no live LLM key is configured.

    Follows contrasting paths based strictly on tool observations:
    - Balanced / settled -> NO_ACTION.
    - Missing return evidence -> `request_evidence` -> WAITING_FOR_EVIDENCE.
    - Return evidence present -> `extract_scale_reading` -> if candidate differs from
      recorded return and yields balanced `simulate_reconciliation`, propose REVIEW_AND_RESUBMIT;
      otherwise recommend JOINT_REWEIGH.
    """

    model_id: str = "deterministic-assurance-v1"

    def choose_action(
        self,
        observations: list[dict[str, Any]],
        allowed_tools: list[str],
        *,
        step: int,
        timeout_s: float,
    ) -> AgentDecision:
        called = [obs.get("tool_name") for obs in observations if obs.get("tool_name")]
        by_tool: dict[str, dict[str, Any]] = {}
        for obs in observations:
            if obs.get("tool_name"):
                by_tool[str(obs["tool_name"])] = obs

        # Step 1: Always load authoritative job snapshot
        if "get_job_snapshot" not in called:
            return AgentDecision(action="call_tool", tool_name="get_job_snapshot", arguments={})

        snap = by_tool["get_job_snapshot"].get("data", {})
        if snap.get("returned_ornament_g") is None or snap.get("returned_scrap_g") is None:
            return AgentDecision(
                action="finish",
                final_status="MANUAL_REVIEW",
                hypotheses=[
                    AgentHypothesis(
                        code="RETURN_NOT_SUBMITTED",
                        description="No return weighing has been recorded yet for this job.",
                        state="SUPPORTED",
                        evidence_refs=[],
                    )
                ],
                next_action=AgentNextAction(
                    type="NO_ACTION",
                    recipient_role="jeweller",
                    reason_code="NO_RETURN_RECORDED",
                    message="Submit a return weighing before running discrepancy investigation.",
                ),
                summary="No return weights are recorded yet; investigation is not required.",
            )

        # Step 2: Run deterministic reconciliation on recorded return weights
        if "reconcile_return" not in called:
            return AgentDecision(action="call_tool", tool_name="reconcile_return", arguments={})

        rec_data = by_tool["reconcile_return"].get("data", {})
        if rec_data.get("status") == "BALANCED":
            return AgentDecision(
                action="finish",
                final_status="COMPLETED",
                hypotheses=[],
                next_action=AgentNextAction(
                    type="NO_ACTION",
                    recipient_role="both",
                    reason_code="WITHIN_TOLERANCE",
                    message="Recorded return is within ±0.005g tolerance; proceed with dual-party approval.",
                ),
                summary="Recorded return is balanced within ±0.005g; both parties may review and approve.",
            )

        # Step 3: Check attached return evidence
        if "list_evidence" not in called:
            return AgentDecision(
                action="call_tool",
                tool_name="list_evidence",
                arguments={"kind": "return"},
            )

        evidence_items = by_tool["list_evidence"].get("data", {}).get("items", [])
        if not evidence_items:
            return AgentDecision(
                action="call_tool",
                tool_name="request_evidence",
                arguments={
                    "kind": "return_scale",
                    "reason_code": "RETURN_PHOTO_MISSING",
                    "recipient_role": "both",
                    "message": (
                        f"A {rec_data.get('direction', 'weight').lower()} of {rec_data.get('variance_g')}g is recorded, "
                        "but no return-scale photo is attached. Please upload a clear scale photo for joint review."
                    ),
                },
            )

        # Step 4: Extract OCR candidate from attached return evidence (up to return_scale & scrap_scale)
        extracted_ids = {
            obs.get("data", {}).get("evidence_id")
            for obs in observations
            if obs.get("tool_name") == "extract_scale_reading"
        }
        for item in evidence_items:
            ev_id = item.get("evidence_id")
            if ev_id and ev_id not in extracted_ids:
                return AgentDecision(
                    action="call_tool",
                    tool_name="extract_scale_reading",
                    arguments={"evidence_id": ev_id, "region": "scale"},
                )

        # Build candidate ornament & scrap from extracted readings if available
        candidate_ornament = Decimal(str(snap["returned_ornament_g"]))
        candidate_scrap = Decimal(str(snap["returned_scrap_g"]))
        evidence_refs: list[str] = []
        ocr_found_diff = False

        for obs in observations:
            if obs.get("tool_name") != "extract_scale_reading":
                continue
            d = obs.get("data", {})
            if d.get("evidence_id"):
                evidence_refs.append(str(d["evidence_id"]))
            w_str = d.get("weight_grams")
            if w_str is None:
                continue
            w_dec = Decimal(str(w_str))
            if d.get("kind") == "return_scale":
                if w_dec != candidate_ornament:
                    ocr_found_diff = True
                candidate_ornament = w_dec
            elif d.get("kind") == "scrap_scale":
                if w_dec != candidate_scrap:
                    ocr_found_diff = True
                candidate_scrap = w_dec

        if ocr_found_diff and "simulate_reconciliation" not in called:
            return AgentDecision(
                action="call_tool",
                tool_name="simulate_reconciliation",
                arguments={
                    "ornament_g": format(candidate_ornament, "f"),
                    "scrap_g": format(candidate_scrap, "f"),
                },
            )

        sim_obs = by_tool.get("simulate_reconciliation", {}).get("data")
        if sim_obs and sim_obs.get("status") == "BALANCED":
            return AgentDecision(
                action="finish",
                final_status="COMPLETED",
                hypotheses=[
                    AgentHypothesis(
                        code="SCALE_ENTRY_MISMATCH",
                        description=(
                            f"Uploaded scale photo reading ({format(candidate_ornament, 'f')}g ornament, "
                            f"{format(candidate_scrap, 'f')}g scrap) reconciles to {sim_obs.get('variance_g')}g variance."
                        ),
                        state="SUPPORTED",
                        evidence_refs=evidence_refs,
                    )
                ],
                next_action=AgentNextAction(
                    type="REVIEW_AND_RESUBMIT",
                    recipient_role="jeweller",
                    reason_code="CANDIDATE_MATCHES_BALANCED",
                    message=(
                        f"Evidence suggests {format(candidate_ornament, 'f')}g ornament and "
                        f"{format(candidate_scrap, 'f')}g scrap (0.000g variance). Review the photo and resubmit a confirmed return if accurate."
                    ),
                ),
                summary=(
                    f"Recorded variance is {rec_data.get('variance_g')}g, but attached scale evidence "
                    f"reconciles cleanly in what-if simulation. Human review and resubmission recommended."
                ),
            )

        return AgentDecision(
            action="finish",
            final_status="COMPLETED",
            hypotheses=[
                AgentHypothesis(
                    code="VERIFIED_DISCREPANCY_REMAINS",
                    description="Attached evidence does not resolve the recorded weight variance.",
                    state="SUPPORTED",
                    evidence_refs=evidence_refs,
                )
            ],
            next_action=AgentNextAction(
                type="JOINT_REWEIGH",
                recipient_role="both",
                reason_code="DISCREPANCY_UNRESOLVED",
                message=(
                    f"A {rec_data.get('variance_g')}g {rec_data.get('direction', '').lower()} remains after reviewing evidence. "
                    "Recommend a joint re-weighing of ornament and scrap before bilateral approval."
                ),
            ),
            summary=(
                f"Discrepancy of {rec_data.get('variance_g')}g remains unresolved after reviewing "
                f"{len(evidence_refs)} evidence item(s); joint re-weighing recommended."
            ),
        )


def build_default_agent_provider() -> AgentProvider:
    """Return the configured Phase 2 provider (deterministic fallback when no Gemini key)."""
    if settings.GEMINI_API_KEY:
        return GeminiAgentProvider()
    return RuleBasedAssuranceProvider()


class GeminiAgentProvider:
    """Gemini-backed AgentProvider with structured JSON decision output and safe fallback."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        model_id: str | None = None,
    ) -> None:
        self.api_key = api_key or settings.GEMINI_API_KEY
        self.model_id = model_id or settings.GEMINI_MODEL_ID

    def choose_action(
        self,
        observations: list[dict[str, Any]],
        allowed_tools: list[str],
        *,
        step: int,
        timeout_s: float,
    ) -> AgentDecision:
        if not self.api_key:
            raise AgentProviderError("GEMINI_API_KEY is not configured.")

        try:
            from google import genai
            from google.genai import types
        except Exception as exc:  # pragma: no cover
            raise AgentProviderError(f"google-genai SDK unavailable: {exc}") from exc

        from app.agents.agent_tools import TOOL_CONTRACTS

        tool_contracts = {
            name: TOOL_CONTRACTS[name]
            for name in allowed_tools
            if name in TOOL_CONTRACTS
        }
        decision_schema = AgentDecision.model_json_schema()
        system_instruction = (
            "You are SwarnaSetu's Gold Job-Work Assurance Agent. "
            "Your role is strictly read-only and advisory: never invent weights, purity, or identities, "
            "and never propose or execute binding settlement, wage, ghat, or trust-score changes. "
            "Only cite evidence_refs that actually appeared in prior tool observations. "
            "Distinguish hypothetical simulated weights from measured weights. "
            "Return ONLY valid JSON conforming to the AgentDecision schema."
        )
        prompt = (
            f"Step: {step}\n"
            f"Allowed Tools & Argument Contracts:\n{json.dumps(tool_contracts, indent=2)}\n\n"
            f"AgentDecision JSON Schema:\n{json.dumps(decision_schema, indent=2)}\n\n"
            f"Observations JSON:\n{json.dumps(observations, default=str)}\n\n"
            "Return ONLY a single JSON object matching AgentDecision."
        )
        timeout_ms = max(10000, int(timeout_s * 1000))
        http_opts = types.HttpOptions(timeout=timeout_ms)
        client = genai.Client(api_key=self.api_key, http_options=http_opts)
        try:
            response = client.models.generate_content(
                model=self.model_id,
                contents=prompt,
                config=types.GenerateContentConfig(
                    system_instruction=system_instruction,
                    response_mime_type="application/json",
                    temperature=0.0,
                    http_options=http_opts,
                ),
            )
        except TimeoutError as exc:
            raise AgentProviderTimeoutError(str(exc)) from exc
        except Exception as exc:
            if "timeout" in str(exc).lower() or "timed out" in str(exc).lower():
                raise AgentProviderTimeoutError(str(exc)) from exc
            raise AgentProviderTransientError(str(exc)) from exc

        raw = getattr(response, "text", None) or ""
        try:
            parsed = json.loads(raw, parse_float=Decimal)
            return AgentDecision.model_validate(parsed)
        except Exception as exc:
            raise AgentProviderError(f"Malformed Gemini AgentDecision JSON: {exc}") from exc
