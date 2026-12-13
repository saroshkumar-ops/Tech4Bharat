import { mockClient } from "@/lib/mock/store";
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
} from "@/lib/types";

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

export interface ApiClient {
  demoLogin(role: "jeweller" | "karigar", id: number): Promise<void>;
  scanScale(image: Blob): Promise<OcrResult>;
  checkWastage(input: {
    craft_type: CraftType;
    wastage_pct: string;
    issued_weight_g: string;
  }): Promise<PolicyCheck>;
  issueJob(request: IssueJobRequest): Promise<Job>;
  listJobs(filter?: { karigarId?: number; status?: string }): Promise<Job[]>;
  getJob(id: string): Promise<Job>;
  getVoice(jobId: string, language: UiLanguage): Promise<VoiceContract>;
  confirmJob(id: string, body: { method: "tap" | "voice"; voice_transcript?: string }): Promise<Job>;
  advanceMilestone(id: string, milestone: Milestone, note?: string): Promise<Job>;
  submitReturn(
    id: string,
    body: { returned_ornament_g: string; returned_scrap_g: string },
  ): Promise<SettlementResult>;
  approveSettlement(
    id: string,
    party: "jeweller" | "karigar",
    approvingRevision: number,
    acceptVariance?: boolean,
  ): Promise<Job>;
  listKarigars(): Promise<KarigarSummary[]>;
  getKarigar(id: number): Promise<KarigarProfile>;
  getKarigarLedger(id: number): Promise<LedgerEventOut[]>;
  investigateJob(jobId: string, actorRole: "jeweller" | "karigar"): Promise<AgentRun>;
  listAgentRuns(jobId: string, actorRole: "jeweller" | "karigar"): Promise<AgentRun[]>;
  uploadJobEvidence(
    jobId: string,
    image: Blob,
    kind: "return_scale" | "scrap_scale",
    actorRole: "jeweller" | "karigar",
  ): Promise<EvidenceItem>;
}

export const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export const absolutiseMediaUrl = (path: string | null): string | null =>
  path && path.startsWith("/") ? `${API_BASE_URL}${path}` : path;

const TOKEN_STORAGE_KEY = "swarnasetu_auth_token";
const ACTOR_STORAGE_KEY = "swarnasetu_auth_actor";

function getStoredToken(): string | null {
  if (typeof window === "undefined") return null;
  return window.sessionStorage.getItem(TOKEN_STORAGE_KEY);
}

function getStoredActor(): string | null {
  if (typeof window === "undefined") return null;
  return window.sessionStorage.getItem(ACTOR_STORAGE_KEY);
}

function clearStoredAuth(): void {
  if (typeof window !== "undefined") {
    window.sessionStorage.removeItem(TOKEN_STORAGE_KEY);
    window.sessionStorage.removeItem(ACTOR_STORAGE_KEY);
  }
}

async function performDemoLogin(role: "jeweller" | "karigar", id: number): Promise<string> {
  const response = await fetch(`${API_BASE_URL}/api/auth/demo-login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ role, id }),
  });
  if (!response.ok) {
    throw new ApiError(response.status, `Demo login failed for ${role} #${id}.`);
  }
  const data = (await response.json()) as { access_token: string };
  if (typeof window !== "undefined") {
    window.sessionStorage.setItem(TOKEN_STORAGE_KEY, data.access_token);
    window.sessionStorage.setItem(ACTOR_STORAGE_KEY, `${role}:${id}`);
  }
  return data.access_token;
}

async function ensureActorToken(role: "jeweller" | "karigar", id: number): Promise<string> {
  const existing = getStoredToken();
  const actor = getStoredActor();
  if (existing && actor === `${role}:${id}`) return existing;
  return performDemoLogin(role, id);
}

async function request<T>(
  path: string,
  init: RequestInit = {},
  actor?: { role: "jeweller" | "karigar"; id: number },
): Promise<T> {
  const isForm = init.body instanceof FormData;
  const runFetch = async (token: string | null) => {
    const headers: Record<string, string> = {
      ...(isForm ? {} : { "Content-Type": "application/json" }),
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    };
    return fetch(`${API_BASE_URL}${path}`, {
      ...init,
      headers: { ...headers, ...(init.headers as Record<string, string> | undefined) },
    });
  };

  let token = actor ? await ensureActorToken(actor.role, actor.id) : getStoredToken();
  let response = await runFetch(token);

  if (response.status === 401 && actor) {
    clearStoredAuth();
    token = await performDemoLogin(actor.role, actor.id);
    response = await runFetch(token);
  }

  if (!response.ok) {
    const body = (await response.json().catch(() => null)) as { detail?: unknown } | null;
    const message =
      typeof body?.detail === "string"
        ? body.detail
        : "The request was rejected. Check the entered values and try again.";
    throw new ApiError(response.status, message);
  }

  return response.json() as Promise<T>;
}

function normalizeJobMedia(job: Job): Job {
  return {
    ...job,
    scale_photo_path: absolutiseMediaUrl(job.scale_photo_path),
    voice_audio_path: absolutiseMediaUrl(job.voice_audio_path),
  };
}

interface BackendIssueCandidates {
  status: "OK" | "PARTIAL" | "FAILED";
  message?: string;
  weight_grams?: string | null;
  purity_karat?: string | null;
  ornament_type?: string | null;
  notes?: string | null;
  suggested_craft_type?: CraftType | null;
  evidence_digests?: { scale?: string };
  ocr_result?: OcrResult | null;
}

const liveClient: ApiClient = {
  async demoLogin(role, id) {
    await performDemoLogin(role, id);
  },

  async scanScale(image: Blob): Promise<OcrResult> {
    const form = new FormData();
    form.append("scale_image", image, "scale.jpg");
    const res = await request<BackendIssueCandidates>(
      "/api/jobs/ocr",
      { method: "POST", body: form },
      { role: "jeweller", id: 1 },
    );
    if (res.status === "FAILED" || (!res.ocr_result && !res.weight_grams)) {
      throw new ApiError(422, res.message ?? "Could not extract weight from scale image.");
    }
    return {
      weight_grams: res.ocr_result?.weight_grams ?? res.weight_grams ?? "0.000",
      purity_karat: res.ocr_result?.purity_karat ?? res.purity_karat ?? "22K",
      ornament_type: res.ocr_result?.ornament_type ?? res.ornament_type ?? "Gold Ornament",
      notes: res.ocr_result?.notes ?? res.notes ?? "",
      confidence: res.ocr_result?.confidence ?? "0.90",
      suggested_craft_type: res.ocr_result?.suggested_craft_type ?? res.suggested_craft_type ?? null,
      scale_evidence_digest: res.evidence_digests?.scale ?? null,
    };
  },

  async checkWastage(input) {
    return request<PolicyCheck>(
      "/api/wastage/check",
      {
        method: "POST",
        body: JSON.stringify(input),
      },
      { role: "jeweller", id: 1 },
    );
  },

  async issueJob(body: IssueJobRequest): Promise<Job> {
    const job = await request<Job>(
      "/api/jobs/issue",
      {
        method: "POST",
        body: JSON.stringify(body),
      },
      { role: "jeweller", id: body.jeweller_id || 1 },
    );
    return normalizeJobMedia(job);
  },

  async listJobs(filter) {
    const actor: { role: "jeweller" | "karigar"; id: number } =
      filter?.karigarId !== undefined
        ? { role: "karigar", id: filter.karigarId }
        : { role: "jeweller", id: 1 };
    const params = new URLSearchParams();
    if (filter?.karigarId !== undefined) params.set("karigar_id", String(filter.karigarId));
    if (filter?.status) params.set("status", filter.status);
    const qs = params.toString();
    const jobs = await request<Job[]>(`/api/jobs${qs ? `?${qs}` : ""}`, {}, actor);
    return jobs.map(normalizeJobMedia);
  },

  async getJob(id: string): Promise<Job> {
    const storedKarigar =
      typeof window !== "undefined" ? Number(window.localStorage.getItem("swarnasetu_karigar_id") || "1") : 1;
    const actor = getStoredActor();
    const resolvedActor: { role: "jeweller" | "karigar"; id: number } =
      actor?.startsWith("karigar:") ? { role: "karigar", id: storedKarigar } : { role: "jeweller", id: 1 };
    const job = await request<Job>(`/api/jobs/${id}`, {}, resolvedActor);
    return normalizeJobMedia(job);
  },

  async getVoice(jobId: string, language: UiLanguage): Promise<VoiceContract> {
    const storedKarigar =
      typeof window !== "undefined" ? Number(window.localStorage.getItem("swarnasetu_karigar_id") || "1") : 1;
    const karigarActor: { role: "jeweller" | "karigar"; id: number } = {
      role: "karigar",
      id: storedKarigar,
    };

    if (language === "EN") {
      const job = await request<Job>(`/api/jobs/${jobId}`, {}, karigarActor);
      const script = `${job.jeweller_name ?? "Lakshmi Jewellers"} issued ${job.issued_weight_g} g of ${job.purity_karat} gold for ${job.ornament_type} with ${job.agreed_ghat_pct}% ghat (${job.agreed_ghat_g} g). Say "Yes" or tap Confirm to accept.`;
      return {
        language: "en",
        script,
        audio_url: null,
        engine: "BROWSER_TTS",
        script_sha256: `en-${job.id}`,
      };
    }

    const voice = await request<VoiceContract>(
      `/api/jobs/${jobId}/voice?lang=${language.toLowerCase()}`,
      {},
      karigarActor,
    );
    return {
      ...voice,
      audio_url: absolutiseMediaUrl(voice.audio_url),
    };
  },

  async confirmJob(id: string, body) {
    const storedKarigar =
      typeof window !== "undefined" ? Number(window.localStorage.getItem("swarnasetu_karigar_id") || "1") : 1;
    const job = await request<Job>(
      `/api/jobs/${id}/confirm`,
      {
        method: "POST",
        body: JSON.stringify(body),
      },
      { role: "karigar", id: storedKarigar },
    );
    return normalizeJobMedia(job);
  },

  async advanceMilestone(id: string, milestone: Milestone, note?: string) {
    const storedKarigar =
      typeof window !== "undefined" ? Number(window.localStorage.getItem("swarnasetu_karigar_id") || "1") : 1;
    const job = await request<Job>(
      `/api/jobs/${id}/milestone`,
      {
        method: "POST",
        body: JSON.stringify({ milestone, note: note ?? "" }),
      },
      { role: "karigar", id: storedKarigar },
    );
    return normalizeJobMedia(job);
  },

  async submitReturn(id: string, body) {
    const res = await request<SettlementResult | { settlement: SettlementResult; job: Job }>(
      `/api/jobs/${id}/return`,
      {
        method: "POST",
        body: JSON.stringify(body),
      },
      { role: "jeweller", id: 1 },
    );
    return "settlement" in res ? res.settlement : res;
  },

  async approveSettlement(
    id: string,
    party: "jeweller" | "karigar",
    approvingRevision: number,
    acceptVariance = false,
  ) {
    const storedKarigar =
      typeof window !== "undefined" ? Number(window.localStorage.getItem("swarnasetu_karigar_id") || "1") : 1;
    const actor: { role: "jeweller" | "karigar"; id: number } =
      party === "jeweller" ? { role: "jeweller", id: 1 } : { role: "karigar", id: storedKarigar };
    const body = {
      party,
      approving_revision: approvingRevision,
      accept_variance: acceptVariance,
    };
    const job = await request<Job>(
      `/api/jobs/${id}/approve`,
      {
        method: "POST",
        body: JSON.stringify(body),
      },
      actor,
    );
    return normalizeJobMedia(job);
  },

  async listKarigars() {
    return request<KarigarSummary[]>("/api/karigars", {}, { role: "jeweller", id: 1 });
  },

  async getKarigar(id: number) {
    const profile = await request<KarigarProfile>(
      `/api/karigars/${id}`,
      {},
      { role: "karigar", id },
    );
    return {
      ...profile,
      kari_kosh: {
        ...profile.kari_kosh,
        recent_jobs: profile.kari_kosh.recent_jobs.map(normalizeJobMedia),
      },
    };
  },

  async getKarigarLedger(id: number) {
    return request<LedgerEventOut[]>(`/api/karigars/${id}/ledger`, {}, { role: "karigar", id });
  },

  async investigateJob(jobId: string, actorRole: "jeweller" | "karigar"): Promise<AgentRun> {
    const storedKarigar =
      typeof window !== "undefined" ? Number(window.localStorage.getItem("swarnasetu_karigar_id") || "1") : 1;
    const actor: { role: "jeweller" | "karigar"; id: number } =
      actorRole === "jeweller" ? { role: "jeweller", id: 1 } : { role: "karigar", id: storedKarigar };
    return request<AgentRun>(`/api/jobs/${jobId}/investigate`, { method: "POST" }, actor);
  },

  async listAgentRuns(jobId: string, actorRole: "jeweller" | "karigar"): Promise<AgentRun[]> {
    const storedKarigar =
      typeof window !== "undefined" ? Number(window.localStorage.getItem("swarnasetu_karigar_id") || "1") : 1;
    const actor: { role: "jeweller" | "karigar"; id: number } =
      actorRole === "jeweller" ? { role: "jeweller", id: 1 } : { role: "karigar", id: storedKarigar };
    try {
      return await request<AgentRun[]>(`/api/jobs/${jobId}/agent-runs`, {}, actor);
    } catch (err) {
      if (err instanceof ApiError && err.status === 404) {
        return [];
      }
      throw err;
    }
  },

  async uploadJobEvidence(
    jobId: string,
    image: Blob,
    kind: "return_scale" | "scrap_scale",
    actorRole: "jeweller" | "karigar",
  ): Promise<EvidenceItem> {
    const storedKarigar =
      typeof window !== "undefined" ? Number(window.localStorage.getItem("swarnasetu_karigar_id") || "1") : 1;
    const actor: { role: "jeweller" | "karigar"; id: number } =
      actorRole === "jeweller" ? { role: "jeweller", id: 1 } : { role: "karigar", id: storedKarigar };
    const form = new FormData();
    form.append("file", image, `${kind}.jpg`);
    form.append("kind", kind);
    const res = await request<EvidenceItem>(`/api/jobs/${jobId}/evidence`, { method: "POST", body: form }, actor);
    return { ...res, url: absolutiseMediaUrl(res.url) };
  },
};

export function isMockMode(): boolean {
  if (typeof window !== "undefined") {
    const queryMode = new URLSearchParams(window.location.search).get("mode");
    if (queryMode === "mock") {
      window.sessionStorage.setItem("swarnasetu_api_mode", "mock");
      return true;
    }
    if (queryMode === "live") {
      window.sessionStorage.setItem("swarnasetu_api_mode", "live");
      return false;
    }
    const stored = window.sessionStorage.getItem("swarnasetu_api_mode");
    if (stored === "mock") return true;
    if (stored === "live") return false;
  }
  return process.env.NEXT_PUBLIC_API_MODE === "mock";
}

export function switchToMockMode(): void {
  if (typeof window !== "undefined") {
    window.sessionStorage.setItem("swarnasetu_api_mode", "mock");
    window.location.reload();
  }
}

export const IS_MOCK_MODE = process.env.NEXT_PUBLIC_API_MODE === "mock";

const getClient = (): ApiClient => (isMockMode() ? mockClient : liveClient);

export const api: ApiClient = {
  demoLogin: (role, id) => getClient().demoLogin(role, id),
  scanScale: (image) => getClient().scanScale(image),
  checkWastage: (input) => getClient().checkWastage(input),
  issueJob: (requestBody) => getClient().issueJob(requestBody),
  listJobs: (filter) => getClient().listJobs(filter),
  getJob: (id) => getClient().getJob(id),
  getVoice: (jobId, language) => getClient().getVoice(jobId, language),
  confirmJob: (id, body) => getClient().confirmJob(id, body),
  advanceMilestone: (id, milestone, note) => getClient().advanceMilestone(id, milestone, note),
  submitReturn: (id, body) => getClient().submitReturn(id, body),
  approveSettlement: (id, party, approvingRevision) =>
    getClient().approveSettlement(id, party, approvingRevision),
  listKarigars: () => getClient().listKarigars(),
  getKarigar: (id) => getClient().getKarigar(id),
  getKarigarLedger: (id) => getClient().getKarigarLedger(id),
  investigateJob: (jobId, actorRole) => getClient().investigateJob(jobId, actorRole),
  listAgentRuns: (jobId, actorRole) => getClient().listAgentRuns(jobId, actorRole),
  uploadJobEvidence: (jobId, image, kind, actorRole) =>
    getClient().uploadJobEvidence(jobId, image, kind, actorRole),
};
