/** Decimal values travel as strings. Never use Number()/parseFloat() for arithmetic. */
export type DecimalString = string;

export type Language = "KN" | "HI" | "TE";
export type UiLanguage = Language | "EN";

export type CraftType = "CASTING" | "PLAIN_HANDCRAFTED" | "FILIGREE" | "STONE_SETTING";

export type Milestone = "ISSUED" | "CASTING" | "SETTING" | "POLISHING" | "READY";

export type JobStatus =
  | "PENDING_KARIGAR_SIGN"
  | "IN_PROGRESS"
  | "RETURN_SUBMITTED"
  | "PENDING_SETTLEMENT_APPROVAL"
  | "SETTLED"
  | "DISPUTE_FLAGGED";

export type WastageStatus = "GREEN" | "AMBER" | "RED";

export interface OcrResult {
  weight_grams: DecimalString;
  purity_karat: string;
  ornament_type: string;
  notes: string;
  confidence: DecimalString;
  suggested_craft_type?: CraftType | null;
  scale_evidence_digest?: string | null;
}

export interface PolicyCheck {
  status: WastageStatus;
  band_min_pct: DecimalString;
  band_max_pct: DecimalString;
  agreed_ghat_g: DecimalString;
  message: string;
  direction?: "WITHIN" | "ABOVE" | "BELOW";
  policy_version?: string;
}

export interface VoiceContract {
  language: UiLanguage | "en" | "kn" | "hi" | "te";
  script: string;
  audio_url: string | null;
  engine: "EDGE_TTS" | "BROWSER_TTS";
  script_sha256: string;
}

export interface SettlementResult {
  issued_g: DecimalString;
  ornament_g: DecimalString;
  scrap_g: DecimalString;
  agreed_ghat_g: DecimalString;
  variance_g: DecimalString;
  status: "BALANCED" | "DISPUTE_FLAGGED";
  deficit_mg: number;
  surplus_mg?: number;
  direction?: "NONE" | "DEFICIT" | "SURPLUS";
  implied_actual_loss_g?: DecimalString;
  loss_pct_of_issued?: DecimalString;
  ghat_used_pct?: DecimalString;
  value_at_risk_inr?: DecimalString | null;
  message: string;
}

export interface Job {
  id: string;
  jeweller_id: number;
  karigar_id: number;
  ornament_type: string;
  craft_type: CraftType;
  purity_karat: string;
  issued_weight_g: DecimalString;
  agreed_ghat_pct: DecimalString;
  agreed_ghat_g: DecimalString;
  wastage_status: WastageStatus;
  wastage_note: string;
  piece_rate_wage: DecimalString;
  due_date: string | null;
  status: JobStatus;
  milestone: Milestone;
  issue_hash: string;
  scale_photo_path: string | null;
  voice_audio_path: string | null;
  voice_script: string | null;
  returned_ornament_g: DecimalString | null;
  returned_scrap_g: DecimalString | null;
  variance_g: DecimalString | null;
  jeweller_approved_at: string | null;
  karigar_approved_at: string | null;
  settlement_hash: string | null;
  return_revision?: number;
  created_at: string;
  updated_at: string;
  karigar_name?: string;
  jeweller_name?: string;
}

export interface KarigarSummary {
  id: number;
  name: string;
  phone: string;
  preferred_language: Language;
  kari_kosh_score: number;
  jobs_completed: number;
  jobs_disputed: number;
  total_gold_handled_g: DecimalString;
  on_time_deliveries: number;
  village?: string | null;
}

export interface KariKoshSummary {
  score: number;
  jobs_completed: number;
  jobs_disputed: number;
  on_time_rate: DecimalString;
  total_gold_handled_g: DecimalString;
  loan_readiness: string;
  recent_jobs: Job[];
}

export interface KarigarProfile {
  karigar: KarigarSummary;
  kari_kosh: KariKoshSummary;
}

export interface LedgerEventOut {
  id: number;
  job_id: string;
  event_type: string;
  payload_json: string;
  prev_hash: string;
  event_hash: string;
  created_at: string;
}

export interface IssueJobRequest {
  jeweller_id: number;
  karigar_id: number;
  ornament_type: string;
  craft_type: CraftType;
  purity_karat: string;
  issued_weight_g: DecimalString;
  agreed_ghat_pct: DecimalString;
  piece_rate_wage: DecimalString;
  due_date: string | null;
  scale_photo_path: string | null;
  scale_evidence_digest?: string | null;
  notes: string;
  wastage_acknowledged?: boolean;
}

// --- Phase 2: Agentic Discrepancy Investigation Contracts (Guide §7 & §9) ---

export type AgentRunStatus =
  | "COMPLETED"
  | "WAITING_FOR_EVIDENCE"
  | "MANUAL_REVIEW"
  | "FAILED"
  | "STALE";

export type AgentTrigger = "RETURN_DISCREPANCY" | "EVIDENCE_UPLOADED" | "MANUAL_INVESTIGATE";

export type ExecutionMode = "gemini" | "deterministic_fallback" | "mock_simulation";

export interface AgentFact {
  code: string;
  label?: string;
  value: string;
  unit?: string;
  source_ref: string;
  verified: boolean;
}

export interface AgentHypothesis {
  code: string;
  description?: string;
  state: "UNVERIFIED" | "SUPPORTED" | "REJECTED";
  evidence_refs: string[];
}

export interface AgentToolStep {
  step: number;
  tool_name: string;
  observation: string;
  recorded_at: string;
}

export interface AgentNextAction {
  type: "REQUEST_EVIDENCE" | "REVIEW_AND_RESUBMIT" | "JOINT_REWEIGH" | "NO_ACTION";
  recipient_role: "jeweller" | "karigar" | "both";
  reason_code: string;
  message: string;
}

export interface EvidenceItem {
  evidence_id: string;
  kind: "issue_scale" | "return_scale" | "scrap_scale";
  url: string | null;
  digest: string;
  uploader_role: "jeweller" | "karigar";
  revision: number;
  uploaded_at: string;
}

export interface AgentRun {
  run_id: string;
  job_id: string;
  snapshot_version: number;
  trigger: AgentTrigger;
  status: AgentRunStatus;
  execution_mode?: ExecutionMode;
  model_id?: string;
  is_mock_simulation?: boolean;
  facts: AgentFact[];
  hypotheses: AgentHypothesis[];
  tool_calls: AgentToolStep[];
  simulated_reconciliation?: SettlementResult | null;
  next_action: AgentNextAction;
  human_approval_required: true;
  summary: string;
  evidence_items?: EvidenceItem[];
  created_at: string;
}
