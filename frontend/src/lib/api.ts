import { evaluateWastagePolicy, mockClient } from "@/lib/mock/store";
import type {
  CraftType,
  IssueJobRequest,
  Job,
  KarigarProfile,
  KarigarSummary,
  Language,
  LedgerEventOut,
  Milestone,
  OcrResult,
  PolicyCheck,
  SettlementResult,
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
  getVoice(jobId: string, language: Language): Promise<VoiceContract>;
  confirmJob(id: string, body: { method: "tap" | "voice"; voice_transcript?: string }): Promise<Job>;
  advanceMilestone(id: string, milestone: Milestone, note?: string): Promise<Job>;
  submitReturn(
    id: string,
    body: { returned_ornament_g: string; returned_scrap_g: string },
  ): Promise<SettlementResult>;
  approveSettlement(id: string, party: "jeweller" | "karigar", approvingRevision?: number): Promise<Job>;
  listKarigars(): Promise<KarigarSummary[]>;
  getKarigar(id: number): Promise<KarigarProfile>;
  getKarigarLedger(id: number): Promise<LedgerEventOut[]>;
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

async function request<T>(path: string, init: RequestInit = {}, authToken?: string): Promise<T> {
  const isForm = init.body instanceof FormData;
  const token = authToken ?? getStoredToken();
  const headers: Record<string, string> = {
    ...(isForm ? {} : { "Content-Type": "application/json" }),
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
  };

  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers: { ...headers, ...(init.headers as Record<string, string> | undefined) },
  });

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
    const token = await ensureActorToken("jeweller", 1);
    const form = new FormData();
    form.append("scale_image", image, "scale.jpg");
    const res = await request<BackendIssueCandidates>(
      "/api/jobs/ocr",
      { method: "POST", body: form },
      token,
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
    try {
      return await request<PolicyCheck>("/api/wastage/check", {
        method: "POST",
        body: JSON.stringify(input),
      });
    } catch (err) {
      if (err instanceof ApiError && (err.status === 404 || err.status === 405)) {
        return evaluateWastagePolicy(input.craft_type, input.wastage_pct, input.issued_weight_g);
      }
      throw err;
    }
  },

  async issueJob(body: IssueJobRequest): Promise<Job> {
    const token = await ensureActorToken("jeweller", body.jeweller_id || 1);
    const job = await request<Job>(
      "/api/jobs/issue",
      {
        method: "POST",
        body: JSON.stringify(body),
      },
      token,
    );
    return normalizeJobMedia(job);
  },

  async listJobs(filter) {
    const token =
      filter?.karigarId !== undefined
        ? await ensureActorToken("karigar", filter.karigarId)
        : await ensureActorToken("jeweller", 1);
    const params = new URLSearchParams();
    if (filter?.karigarId !== undefined) params.set("karigar_id", String(filter.karigarId));
    if (filter?.status) params.set("status", filter.status);
    const qs = params.toString();
    const jobs = await request<Job[]>(`/api/jobs${qs ? `?${qs}` : ""}`, {}, token);
    return jobs.map(normalizeJobMedia);
  },

  async getJob(id: string): Promise<Job> {
    const job = await request<Job>(`/api/jobs/${id}`);
    return normalizeJobMedia(job);
  },

  async getVoice(jobId: string, language: Language): Promise<VoiceContract> {
    try {
      const voice = await request<VoiceContract>(
        `/api/jobs/${jobId}/voice?lang=${language.toLowerCase()}`,
      );
      return {
        ...voice,
        audio_url: absolutiseMediaUrl(voice.audio_url),
      };
    } catch (err) {
      if (err instanceof ApiError && (err.status === 404 || err.status === 405)) {
        return mockClient.getVoice(jobId, language);
      }
      throw err;
    }
  },

  async confirmJob(id: string, body) {
    const job = await request<Job>(`/api/jobs/${id}/confirm`, {
      method: "POST",
      body: JSON.stringify(body),
    });
    return normalizeJobMedia(job);
  },

  async advanceMilestone(id: string, milestone: Milestone, note?: string) {
    const job = await request<Job>(`/api/jobs/${id}/milestone`, {
      method: "POST",
      body: JSON.stringify({ milestone, note: note ?? "" }),
    });
    return normalizeJobMedia(job);
  },

  async submitReturn(id: string, body) {
    const token = await ensureActorToken("jeweller", 1);
    const res = await request<SettlementResult | { settlement: SettlementResult; job: Job }>(
      `/api/jobs/${id}/return`,
      {
        method: "POST",
        body: JSON.stringify(body),
      },
      token,
    );
    return "settlement" in res ? res.settlement : res;
  },

  async approveSettlement(id: string, party: "jeweller" | "karigar", approvingRevision?: number) {
    const token =
      party === "jeweller" ? await ensureActorToken("jeweller", 1) : getStoredToken() ?? undefined;
    const body =
      approvingRevision !== undefined
        ? { party, approving_revision: approvingRevision }
        : { party };
    const job = await request<Job>(
      `/api/jobs/${id}/approve`,
      {
        method: "POST",
        body: JSON.stringify(body),
      },
      token,
    );
    return normalizeJobMedia(job);
  },

  async listKarigars() {
    const token = await ensureActorToken("jeweller", 1);
    return request<KarigarSummary[]>("/api/karigars", {}, token);
  },

  async getKarigar(id: number) {
    const token = await ensureActorToken("karigar", id);
    const profile = await request<KarigarProfile>(`/api/karigars/${id}`, {}, token);
    return {
      ...profile,
      kari_kosh: {
        ...profile.kari_kosh,
        recent_jobs: profile.kari_kosh.recent_jobs.map(normalizeJobMedia),
      },
    };
  },

  async getKarigarLedger(id: number) {
    const token = await ensureActorToken("karigar", id);
    return request<LedgerEventOut[]>(`/api/karigars/${id}/ledger`, {}, token);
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
};
