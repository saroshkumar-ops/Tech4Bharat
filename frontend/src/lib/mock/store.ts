import { classifyVariance, diffMg, formatGrams, parseGrams, previewGhatMg, sumMg, type Milligrams } from "@/lib/mg";
import type {
  AgentRun,
  CraftType,
  EvidenceItem,
  IssueJobRequest,
  Job,
  KarigarProfile,
  KarigarSummary,
  LedgerEventOut,
  Milestone,
  OcrResult,
  PolicyCheck,
  SettlementResult,
  UiLanguage,
  VoiceContract,
  WastageStatus,
} from "@/lib/types";

const delay = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms));

const CRAFT_BANDS: Record<CraftType, { min: string; max: string }> = {
  CASTING: { min: "1.50", max: "2.50" },
  PLAIN_HANDCRAFTED: { min: "3.00", max: "4.00" },
  FILIGREE: { min: "6.00", max: "9.00" },
  STONE_SETTING: { min: "6.00", max: "9.00" },
};

const VOICE_SCRIPTS: Record<UiLanguage, (job: Job) => string> = {
  EN: (job) =>
    `${job.jeweller_name ?? "Lakshmi Jewellers"} issued ${job.issued_weight_g} g of ${job.purity_karat} gold for ${job.ornament_type} with ${job.agreed_ghat_pct}% ghat (${job.agreed_ghat_g} g). Say “Yes” or tap Confirm to accept.`,
  KN: (job) =>
    `ಲಕ್ಷ್ಮಿ ಜ್ಯುವೆಲರ್ಸ್ ಅವರು ನಿಮಗೆ ${job.issued_weight_g} ಗ್ರಾಂ ${job.purity_karat} ಚಿನ್ನವನ್ನು ${job.ornament_type} ಮಾಡಲು ನೀಡಿದ್ದಾರೆ. ಘಾಟ್ ${job.agreed_ghat_pct} ಶೇಕಡಾ (${job.agreed_ghat_g} ಗ್ರಾಂ) ನಿಗದಿಯಾಗಿದೆ. ಒಪ್ಪಿದರೆ “ಹೌದು” ಎಂದು ಹೇಳಿ ಅಥವಾ ಹಸಿರು ಬಟನ್ ಒತ್ತಿ.`,
  HI: (job) =>
    `लक्ष्मी ज्वैलर्स ने आपको ${job.issued_weight_g} ग्राम ${job.purity_karat} सोना ${job.ornament_type} बनाने के लिए दिया है। घाट ${job.agreed_ghat_pct} प्रतिशत (${job.agreed_ghat_g} ग्राम) तय हुआ है। सहमत हैं तो “हाँ” बोलें या हरा बटन दबाएँ।`,
  TE: (job) =>
    `లక్ష్మీ జ్యువెలర్స్ మీకు ${job.issued_weight_g} గ్రాములు ${job.purity_karat} బంగారాన్ని ${job.ornament_type} చేయడానికి ఇచ్చారు. ఘాట్ ${job.agreed_ghat_pct} శాతం (${job.agreed_ghat_g} గ్రాములు) నిర్ణయించారు. అంగీకరిస్తే “అవును” అనండి లేదా ఆకుపచ్చ బటన్ నొక్కండి.`,
};

const KARIGARS: KarigarSummary[] = [
  {
    id: 1,
    name: "Ramesh",
    phone: "+919845010001",
    preferred_language: "KN",
    kari_kosh_score: 82,
    jobs_completed: 14,
    jobs_disputed: 0,
    total_gold_handled_g: "412.750",
    on_time_deliveries: 13,
    village: "Chickpet, Bengaluru",
  },
  {
    id: 2,
    name: "Suresh",
    phone: "+919845010002",
    preferred_language: "HI",
    kari_kosh_score: 74,
    jobs_completed: 9,
    jobs_disputed: 1,
    total_gold_handled_g: "265.400",
    on_time_deliveries: 8,
    village: "Zaveri Bazaar, Hubballi",
  },
  {
    id: 3,
    name: "Venkatesh",
    phone: "+919845010003",
    preferred_language: "TE",
    kari_kosh_score: 68,
    jobs_completed: 6,
    jobs_disputed: 0,
    total_gold_handled_g: "184.100",
    on_time_deliveries: 6,
    village: "Ballari",
  },
];

let jobsStore: Job[] = [
  {
    id: "11111111-1111-4111-8111-111111111101",
    jeweller_id: 1,
    karigar_id: 1,
    karigar_name: "Ramesh",
    jeweller_name: "Lakshmi Jewellers",
    ornament_type: "Temple Bangles",
    craft_type: "PLAIN_HANDCRAFTED",
    purity_karat: "22K",
    issued_weight_g: "54.250",
    agreed_ghat_pct: "3.50",
    agreed_ghat_g: "1.899",
    wastage_status: "GREEN",
    wastage_note: "Within fair plain handcrafted band (3.00%–4.00%).",
    piece_rate_wage: "4500.00",
    due_date: new Date(Date.now() + 4 * 86400 * 1000).toISOString(),
    status: "PENDING_KARIGAR_SIGN",
    milestone: "ISSUED",
    issue_hash: "a3f9c2e1b4d8f07192837465a1b2c3d4e5f60718293a4b5c6d7e8f9012345678",
    scale_photo_path: null,
    voice_audio_path: null,
    voice_script: null,
    returned_ornament_g: null,
    returned_scrap_g: null,
    variance_g: null,
    jeweller_approved_at: null,
    karigar_approved_at: null,
    settlement_hash: null,
    created_at: new Date(Date.now() - 3600 * 1000).toISOString(),
    updated_at: new Date(Date.now() - 3600 * 1000).toISOString(),
  },
  {
    id: "11111111-1111-4111-8111-111111111102",
    jeweller_id: 1,
    karigar_id: 1,
    karigar_name: "Ramesh",
    jeweller_name: "Lakshmi Jewellers",
    ornament_type: "Bridal Haram Necklace",
    craft_type: "FILIGREE",
    purity_karat: "22K",
    issued_weight_g: "82.400",
    agreed_ghat_pct: "7.00",
    agreed_ghat_g: "5.768",
    wastage_status: "GREEN",
    wastage_note: "Within fair filigree band (5.50%–8.50%).",
    piece_rate_wage: "9200.00",
    due_date: new Date(Date.now() + 2 * 86400 * 1000).toISOString(),
    status: "IN_PROGRESS",
    milestone: "SETTING",
    issue_hash: "c9e14a7b2d8011223344556677889900aabbccddeeff00112233445566778899",
    scale_photo_path: null,
    voice_audio_path: null,
    voice_script: null,
    returned_ornament_g: null,
    returned_scrap_g: null,
    variance_g: null,
    jeweller_approved_at: null,
    karigar_approved_at: null,
    settlement_hash: null,
    created_at: new Date(Date.now() - 2 * 86400 * 1000).toISOString(),
    updated_at: new Date(Date.now() - 6 * 3600 * 1000).toISOString(),
  },
  {
    id: "11111111-1111-4111-8111-111111111103",
    jeweller_id: 1,
    karigar_id: 2,
    karigar_name: "Suresh",
    jeweller_name: "Lakshmi Jewellers",
    ornament_type: "Plain Kadas",
    craft_type: "PLAIN_HANDCRAFTED",
    purity_karat: "22K",
    issued_weight_g: "36.000",
    agreed_ghat_pct: "3.00",
    agreed_ghat_g: "1.080",
    wastage_status: "GREEN",
    wastage_note: "Within fair handcrafted band (2.50%–4.50%).",
    piece_rate_wage: "3100.00",
    due_date: new Date(Date.now() - 86400 * 1000).toISOString(),
    status: "SETTLED",
    milestone: "READY",
    issue_hash: "7d4b2a190c8e7f6a5b4c3d2e1f0a9b8c7d6e5f4a3b2c1d0e9f8a7b6c5d4e3f2a",
    scale_photo_path: null,
    voice_audio_path: null,
    voice_script: null,
    returned_ornament_g: "33.920",
    returned_scrap_g: "1.000",
    variance_g: "0.000",
    jeweller_approved_at: new Date(Date.now() - 12 * 3600 * 1000).toISOString(),
    karigar_approved_at: new Date(Date.now() - 11 * 3600 * 1000).toISOString(),
    settlement_hash: "e8f7d6c5b4a39281706f5e4d3c2b1a0987654321fedcba0987654321abcdef01",
    created_at: new Date(Date.now() - 5 * 86400 * 1000).toISOString(),
    updated_at: new Date(Date.now() - 11 * 3600 * 1000).toISOString(),
  },
];

const ledgerStore: LedgerEventOut[] = [
  {
    id: 1,
    job_id: "11111111-1111-4111-8111-111111111101",
    event_type: "JOB_ISSUED",
    payload_json: JSON.stringify({ issued_weight_g: "54.250", agreed_ghat_pct: "3.50", agreed_ghat_g: "1.899" }),
    prev_hash: "0".repeat(64),
    event_hash: "a3f9c2e1b4d8f07192837465a1b2c3d4e5f60718293a4b5c6d7e8f9012345678",
    created_at: new Date(Date.now() - 3600 * 1000).toISOString(),
  },
  {
    id: 2,
    job_id: "11111111-1111-4111-8111-111111111103",
    event_type: "SETTLED",
    payload_json: JSON.stringify({ ornament_g: "33.920", scrap_g: "1.000", variance_g: "0.000" }),
    prev_hash: "7d4b2a190c8e7f6a5b4c3d2e1f0a9b8c7d6e5f4a3b2c1d0e9f8a7b6c5d4e3f2a",
    event_hash: "e8f7d6c5b4a39281706f5e4d3c2b1a0987654321fedcba0987654321abcdef01",
    created_at: new Date(Date.now() - 11 * 3600 * 1000).toISOString(),
  },
];

let evidenceStore: Record<string, EvidenceItem[]> = {};
let agentRunsStore: Record<string, AgentRun[]> = {};

function pseudoHash(seed: string): string {
  let acc = 2166136261;
  for (let i = 0; i < seed.length; i += 1) {
    acc ^= seed.charCodeAt(i);
    acc = Math.imul(acc, 16777619);
  }
  return Math.abs(acc).toString(16).padStart(8, "0").repeat(8).slice(0, 64);
}

export function evaluateWastagePolicy(
  craftType: CraftType,
  wastagePct: string,
  issuedWeightG: string,
): PolicyCheck {
  const band = CRAFT_BANDS[craftType];
  const issuedMg = parseGrams(issuedWeightG) ?? (54250 as Milligrams);
  const ghatMg = previewGhatMg(issuedMg, wastagePct) ?? (0 as Milligrams);
  const ghatG = formatGrams(ghatMg);

  const pctNum = Number(wastagePct);
  const minNum = Number(band.min);
  const maxNum = Number(band.max);

  let status: WastageStatus = "GREEN";
  let direction: PolicyCheck["direction"] = "WITHIN";
  let message = `Within fair ${craftType.toLowerCase().replace("_", " ")} band (${band.min}%–${band.max}%).`;

  if (pctNum > maxNum + 2) {
    status = "RED";
    direction = "ABOVE";
    message = `Outlier: ${wastagePct}% exceeds standard ${band.min}%–${band.max}% band. Confirm carefully.`;
  } else if (pctNum > maxNum || pctNum < minNum) {
    status = "AMBER";
    direction = pctNum > maxNum ? "ABOVE" : "BELOW";
    message =
      pctNum > maxNum
        ? `Slightly above standard ${band.min}%–${band.max}% band. Review with karigar.`
        : `Below standard ${band.min}%–${band.max}% band. Ensure artisan has sufficient allowance.`;
  }

  return {
    status,
    band_min_pct: band.min,
    band_max_pct: band.max,
    agreed_ghat_g: ghatG,
    message,
    direction,
  };
}

export const mockClient = {
  async demoLogin(role: "jeweller" | "karigar", id: number): Promise<void> {
    void role;
    void id;
  },

  async scanScale(image: Blob): Promise<OcrResult> {
    void image;
    await delay(900);
    return {
      weight_grams: "54.250",
      purity_karat: "22K",
      ornament_type: "Temple Bangles",
      notes: "Digital scale lock: 54.250g | Handwritten chit: Ramesh wedding batch",
      confidence: "0.97",
    };
  },

  async checkWastage(input: {
    craft_type: CraftType;
    wastage_pct: string;
    issued_weight_g: string;
  }): Promise<PolicyCheck> {
    await delay(180);
    return evaluateWastagePolicy(input.craft_type, input.wastage_pct, input.issued_weight_g);
  },

  async issueJob(req: IssueJobRequest): Promise<Job> {
    await delay(350);
    const karigar = KARIGARS.find((k) => k.id === req.karigar_id) ?? KARIGARS[0];
    const policy = evaluateWastagePolicy(req.craft_type, req.agreed_ghat_pct, req.issued_weight_g);
    const now = new Date().toISOString();
    const id = `11111111-1111-4111-8111-${String(jobsStore.length + 111111111101).slice(-12)}`;
    const issueHash = pseudoHash(`${id}|${req.issued_weight_g}|${now}`);

    const created: Job = {
      id,
      jeweller_id: req.jeweller_id,
      karigar_id: req.karigar_id,
      karigar_name: karigar.name,
      jeweller_name: "Lakshmi Jewellers",
      ornament_type: req.ornament_type,
      craft_type: req.craft_type,
      purity_karat: req.purity_karat,
      issued_weight_g: req.issued_weight_g,
      agreed_ghat_pct: req.agreed_ghat_pct,
      agreed_ghat_g: policy.agreed_ghat_g,
      wastage_status: policy.status,
      wastage_note: policy.message,
      piece_rate_wage: req.piece_rate_wage,
      due_date: req.due_date,
      status: "PENDING_KARIGAR_SIGN",
      milestone: "ISSUED",
      issue_hash: issueHash,
      scale_photo_path: req.scale_photo_path,
      voice_audio_path: null,
      voice_script: null,
      returned_ornament_g: null,
      returned_scrap_g: null,
      variance_g: null,
      jeweller_approved_at: null,
      karigar_approved_at: null,
      settlement_hash: null,
      created_at: now,
      updated_at: now,
    };

    created.voice_script = VOICE_SCRIPTS[karigar.preferred_language](created);
    jobsStore = [created, ...jobsStore];
    ledgerStore.push({
      id: ledgerStore.length + 1,
      job_id: created.id,
      event_type: "JOB_ISSUED",
      payload_json: JSON.stringify({
        issued_weight_g: created.issued_weight_g,
        agreed_ghat_g: created.agreed_ghat_g,
      }),
      prev_hash: "0".repeat(64),
      event_hash: issueHash,
      created_at: now,
    });
    return created;
  },

  async listJobs(filter?: { karigarId?: number; status?: string }): Promise<Job[]> {
    await delay(220);
    return jobsStore.filter((job) => {
      if (filter?.karigarId !== undefined && job.karigar_id !== filter.karigarId) return false;
      if (filter?.status && job.status !== filter.status) return false;
      return true;
    });
  },

  async getJob(id: string): Promise<Job> {
    await delay(160);
    const found = jobsStore.find((j) => j.id === id);
    if (!found) throw new Error(`Job ${id} not found.`);
    return found;
  },

  async getVoice(jobId: string, language: UiLanguage): Promise<VoiceContract> {
    await delay(200);
    const job = jobsStore.find((j) => j.id === jobId) ?? jobsStore[0];
    const script = VOICE_SCRIPTS[language](job);
    return {
      language: language.toLowerCase() as VoiceContract["language"],
      script,
      audio_url: null,
      engine: "BROWSER_TTS",
      script_sha256: pseudoHash(script),
    };
  },

  async confirmJob(id: string, body: { method: "tap" | "voice"; voice_transcript?: string }): Promise<Job> {
    void body;
    await delay(250);
    const now = new Date().toISOString();
    jobsStore = jobsStore.map((job) =>
      job.id === id ? { ...job, status: "IN_PROGRESS", milestone: "CASTING", updated_at: now } : job,
    );
    return this.getJob(id);
  },

  async advanceMilestone(id: string, milestone: Milestone, note?: string): Promise<Job> {
    void note;
    await delay(200);
    const now = new Date().toISOString();
    jobsStore = jobsStore.map((job) => (job.id === id ? { ...job, milestone, updated_at: now } : job));
    return this.getJob(id);
  },

  async submitReturn(
    id: string,
    body: { returned_ornament_g: string; returned_scrap_g: string },
  ): Promise<SettlementResult> {
    await delay(300);
    const job = await this.getJob(id);
    const issuedMg = parseGrams(job.issued_weight_g) ?? (0 as Milligrams);
    const ornamentMg = parseGrams(body.returned_ornament_g) ?? (0 as Milligrams);
    const scrapMg = parseGrams(body.returned_scrap_g) ?? (0 as Milligrams);
    const ghatMg = parseGrams(job.agreed_ghat_g) ?? (0 as Milligrams);

    const accountedMg = sumMg(ornamentMg, scrapMg, ghatMg);
    const varianceMg = diffMg(issuedMg, accountedMg);
    const varianceG = formatGrams(varianceMg, { signed: true });
    const cls = classifyVariance(varianceMg);
    const isBalanced = cls === "WITHIN_TOLERANCE";
    const now = new Date().toISOString();

    jobsStore = jobsStore.map((item) =>
      item.id === id
        ? {
            ...item,
            returned_ornament_g: body.returned_ornament_g,
            returned_scrap_g: body.returned_scrap_g,
            variance_g: varianceG,
            status: isBalanced ? "PENDING_SETTLEMENT_APPROVAL" : "DISPUTE_FLAGGED",
            milestone: "READY",
            return_revision: (item.return_revision ?? 0) + 1,
            jeweller_approved_at: null,
            karigar_approved_at: null,
            settlement_hash: null,
            updated_at: now,
          }
        : item,
    );

    // Mark prior agent runs on this job as STALE when a new return revision is submitted.
    if (agentRunsStore[id]?.length) {
      agentRunsStore = {
        ...agentRunsStore,
        [id]: agentRunsStore[id].map((r) => ({ ...r, status: "STALE" })),
      };
    }

    const deficitMg = Math.abs(varianceMg);
    return {
      issued_g: job.issued_weight_g,
      ornament_g: body.returned_ornament_g,
      scrap_g: body.returned_scrap_g,
      agreed_ghat_g: job.agreed_ghat_g,
      variance_g: varianceG,
      status: isBalanced ? "BALANCED" : "DISPUTE_FLAGGED",
      deficit_mg: deficitMg,
      message: isBalanced
        ? `Balanced with ${varianceG}g variance (within +/-5 mg tolerance). Awaiting dual-party approval.`
        : `Variance of ${deficitMg} mg exceeds +/-5 mg tolerance. Dispute flagged for joint review.`,
    };
  },

  async approveSettlement(
    id: string,
    party: "jeweller" | "karigar",
    approvingRevision: number,
    acceptVariance = false,
  ): Promise<Job> {
    await delay(260);
    const now = new Date().toISOString();
    const target = jobsStore.find((j) => j.id === id);
    if (!target) {
      throw new Error(`Job ${id} not found.`);
    }
    const currentRev = target.return_revision ?? 1;
    if (approvingRevision !== currentRev) {
      throw new Error(`Stale approval revision ${approvingRevision}; current return_revision is ${currentRev}.`);
    }
    if (target.status === "DISPUTE_FLAGGED" && !acceptVariance) {
      throw new Error("Job has a flagged weight variance; accept variance to approve settlement.");
    }
    jobsStore = jobsStore.map((job) => {
      if (job.id !== id) return job;
      const jewellerApprovedAt = party === "jeweller" ? now : job.jeweller_approved_at;
      const karigarApprovedAt = party === "karigar" ? now : job.karigar_approved_at;
      const bothApproved = Boolean(jewellerApprovedAt && karigarApprovedAt);
      const settlementHash = bothApproved
        ? pseudoHash(`${job.id}|${job.variance_g ?? "0.000"}|${now}`)
        : job.settlement_hash;

      if (bothApproved) {
        const k = KARIGARS.find((item) => item.id === job.karigar_id);
        if (k) {
          k.jobs_completed += 1;
          k.kari_kosh_score = Math.min(100, k.kari_kosh_score + 3);
        }
      }

      return {
        ...job,
        jeweller_approved_at: jewellerApprovedAt,
        karigar_approved_at: karigarApprovedAt,
        status: bothApproved ? "SETTLED" : "PENDING_SETTLEMENT_APPROVAL",
        settlement_hash: settlementHash,
        updated_at: now,
      };
    });
    return this.getJob(id);
  },

  async listKarigars(): Promise<KarigarSummary[]> {
    await delay(180);
    return [...KARIGARS];
  },

  async getKarigar(id: number): Promise<KarigarProfile> {
    await delay(200);
    const karigar = KARIGARS.find((k) => k.id === id) ?? KARIGARS[0];
    const recentJobs = jobsStore.filter((j) => j.karigar_id === karigar.id);
    return {
      karigar: { ...karigar },
      kari_kosh: {
        score: karigar.kari_kosh_score,
        jobs_completed: karigar.jobs_completed,
        jobs_disputed: karigar.jobs_disputed,
        on_time_rate: ((karigar.on_time_deliveries / Math.max(1, karigar.jobs_completed)) * 100).toFixed(2),
        total_gold_handled_g: karigar.total_gold_handled_g,
        loan_readiness: karigar.kari_kosh_score >= 80 ? "EXCELLENT" : karigar.kari_kosh_score >= 50 ? "GOOD" : "BUILDING",
        recent_jobs: recentJobs,
      },
    };
  },

  async getKarigarLedger(id: number): Promise<LedgerEventOut[]> {
    await delay(180);
    const karigarJobIds = new Set(jobsStore.filter((j) => j.karigar_id === id).map((j) => j.id));
    return ledgerStore.filter((ev) => karigarJobIds.has(ev.job_id));
  },

  async investigateJob(jobId: string, actorRole: "jeweller" | "karigar"): Promise<AgentRun> {
    await delay(650);
    const job = await this.getJob(jobId);
    const now = new Date().toISOString();
    const evidence = evidenceStore[jobId] ?? [];
    const hasReturnPhoto = evidence.some((e) => e.kind === "return_scale");
    const rev = job.return_revision ?? 1;
    const varianceG = job.variance_g ?? "0.031";
    const runId = `mock-run-${jobId.slice(-6)}-r${rev}-${(agentRunsStore[jobId]?.length ?? 0) + 1}`;

    if (!hasReturnPhoto) {
      const waitingRun: AgentRun = {
        run_id: runId,
        job_id: jobId,
        snapshot_version: rev,
        trigger: "RETURN_DISCREPANCY",
        status: "WAITING_FOR_EVIDENCE",
        execution_mode: "mock_simulation",
        model_id: "mock-assurance-v1",
        is_mock_simulation: true,
        facts: [
          {
            code: "RECORDED_VARIANCE",
            label: "Recorded discrepancy",
            value: varianceG,
            unit: "g",
            source_ref: "reconcile_return",
            verified: true,
          },
          {
            code: "RETURN_EVIDENCE",
            label: "Return scale photo",
            value: "Missing",
            source_ref: "list_evidence",
            verified: true,
          },
        ],
        hypotheses: [
          {
            code: "MEASUREMENT_NEEDS_VERIFICATION",
            description: "Return scale reading cannot be cross-checked without a scale photo.",
            state: "UNVERIFIED",
            evidence_refs: [],
          },
        ],
        tool_calls: [
          { step: 1, tool_name: "get_job_snapshot", observation: `Loaded revision ${rev} (${job.issued_weight_g} g issued).`, recorded_at: now },
          { step: 2, tool_name: "reconcile_return", observation: `Variance ${varianceG} g exceeds ±0.005 g tolerance.`, recorded_at: now },
          { step: 3, tool_name: "list_evidence", observation: "0 return-scale photos attached.", recorded_at: now },
          { step: 4, tool_name: "request_evidence", observation: "Requested return-scale photo before making a recommendation.", recorded_at: now },
        ],
        simulated_reconciliation: null,
        next_action: {
          type: "REQUEST_EVIDENCE",
          recipient_role: "both",
          reason_code: "RETURN_PHOTO_MISSING",
          message: "Upload a clear return-scale photo so the reading can be verified before re-weighing.",
        },
        human_approval_required: true,
        summary: `A ${varianceG} g discrepancy is recorded, but no return-scale photo is attached yet. Upload a clear scale photo to continue.`,
        evidence_items: evidence,
        created_at: now,
      };
      agentRunsStore = { ...agentRunsStore, [jobId]: [waitingRun, ...(agentRunsStore[jobId] ?? [])] };
      return waitingRun;
    }

    // Contrasting Path A: Conflicting return photo -> OCR candidate + simulated what-if 0.000g
    const simResult: SettlementResult = {
      issued_g: job.issued_weight_g,
      ornament_g: "50.150",
      scrap_g: "2.201",
      agreed_ghat_g: job.agreed_ghat_g,
      variance_g: "0.000",
      status: "BALANCED",
      deficit_mg: 0,
      message: "Simulated what-if balance: 0.000 g variance (candidate values only — not saved).",
    };

    const completedRun: AgentRun = {
      run_id: runId,
      job_id: jobId,
      snapshot_version: rev,
      trigger: evidence.length > 0 ? "EVIDENCE_UPLOADED" : "RETURN_DISCREPANCY",
      status: "COMPLETED",
      execution_mode: "mock_simulation",
      model_id: "mock-assurance-v1",
      is_mock_simulation: true,
      facts: [
        {
          code: "RECORDED_ORNAMENT",
          label: "Submitted ornament weight",
          value: job.returned_ornament_g ?? "50.120",
          unit: "g",
          source_ref: "reconcile_return",
          verified: true,
        },
        {
          code: "CANDIDATE_PHOTO_READING",
          label: "Candidate reading from return photo",
          value: "50.150 g ornament / 2.201 g scrap",
          source_ref: evidence[0]?.evidence_id ?? "return_scale",
          verified: false,
        },
      ],
      hypotheses: [
        {
          code: "TRANSCRIPTION_MISMATCH",
          description: "Submitted return weights differ by 31 mg from the candidate scale photo reading.",
          state: "SUPPORTED",
          evidence_refs: evidence.map((e) => e.evidence_id),
        },
      ],
      tool_calls: [
        { step: 1, tool_name: "get_job_snapshot", observation: `Loaded revision ${rev} (initiated by ${actorRole}).`, recorded_at: now },
        { step: 2, tool_name: "reconcile_return", observation: `Recorded variance ${varianceG} g.`, recorded_at: now },
        { step: 3, tool_name: "extract_scale_reading", observation: "Candidate reading from return photo: 50.150 g ornament, 2.201 g scrap.", recorded_at: now },
        { step: 4, tool_name: "simulate_reconciliation", observation: "What-if simulation with candidate weights gives 0.000 g variance.", recorded_at: now },
        { step: 5, tool_name: "finish_recommendation", observation: "Recommended joint evidence review and corrected return submission.", recorded_at: now },
      ],
      simulated_reconciliation: simResult,
      next_action: {
        type: "REVIEW_AND_RESUBMIT",
        recipient_role: "both",
        reason_code: "CONFLICTING_SCALE_EVIDENCE",
        message: "Both parties should verify the return scale photo. If confirmed, the jeweller can submit a corrected return.",
      },
      human_approval_required: true,
      summary: "Candidate readings from the return scale photo (50.150 g ornament + 2.201 g scrap) balance to 0.000 g variance. Review the photo together and submit a corrected return if accurate.",
      evidence_items: evidence,
      created_at: now,
    };

    agentRunsStore = { ...agentRunsStore, [jobId]: [completedRun, ...(agentRunsStore[jobId] ?? [])] };
    return completedRun;
  },

  async listAgentRuns(jobId: string, actorRole: "jeweller" | "karigar"): Promise<AgentRun[]> {
    void actorRole;
    await delay(140);
    return agentRunsStore[jobId] ?? [];
  },

  async uploadJobEvidence(
    jobId: string,
    image: Blob,
    kind: "return_scale" | "scrap_scale",
    actorRole: "jeweller" | "karigar",
  ): Promise<EvidenceItem> {
    await delay(280);
    const now = new Date().toISOString();
    const job = await this.getJob(jobId);
    const existing = evidenceStore[jobId] ?? [];
    const item: EvidenceItem = {
      evidence_id: `ev-${existing.length + 1}-${Date.now()}`,
      kind,
      url: "/demo/scale-54250.svg",
      digest: pseudoHash(`${jobId}|${kind}|${image.size}|${now}`),
      uploader_role: actorRole,
      revision: job.return_revision ?? 1,
      uploaded_at: now,
    };
    evidenceStore = { ...evidenceStore, [jobId]: [item, ...existing] };
    return item;
  },
};
