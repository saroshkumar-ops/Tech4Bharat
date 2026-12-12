import { mockClient } from "@/lib/mock/store";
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

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const isForm = init.body instanceof FormData;
  const response = await fetch(`${API_BASE_URL}${path}`, {
    ...init,
    headers: {
      ...(isForm ? {} : { "Content-Type": "application/json" }),
      ...init.headers,
    },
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

const liveClient: ApiClient = {
  async scanScale(image: Blob): Promise<OcrResult> {
    const form = new FormData();
    form.append("file", image, "scale.jpg");
    return request<OcrResult>("/api/jobs/ocr", { method: "POST", body: form });
  },

  async checkWastage(input) {
    return request<PolicyCheck>("/api/wastage/check", {
      method: "POST",
      body: JSON.stringify(input),
    });
  },

  async issueJob(body: IssueJobRequest): Promise<Job> {
    const job = await request<Job>("/api/jobs/issue", {
      method: "POST",
      body: JSON.stringify(body),
    });
    return normalizeJobMedia(job);
  },

  async listJobs(filter) {
    const params = new URLSearchParams();
    if (filter?.karigarId !== undefined) params.set("karigar_id", String(filter.karigarId));
    if (filter?.status) params.set("status", filter.status);
    const qs = params.toString();
    const jobs = await request<Job[]>(`/api/jobs${qs ? `?${qs}` : ""}`);
    return jobs.map(normalizeJobMedia);
  },

  async getJob(id: string): Promise<Job> {
    const job = await request<Job>(`/api/jobs/${id}`);
    return normalizeJobMedia(job);
  },

  async getVoice(jobId: string, language: Language): Promise<VoiceContract> {
    const voice = await request<VoiceContract>(`/api/jobs/${jobId}/voice?lang=${language.toLowerCase()}`);
    return {
      ...voice,
      audio_url: absolutiseMediaUrl(voice.audio_url),
    };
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
    return request<SettlementResult>(`/api/jobs/${id}/return`, {
      method: "POST",
      body: JSON.stringify(body),
    });
  },

  async approveSettlement(id: string, party: "jeweller" | "karigar", approvingRevision?: number) {
    const body =
      approvingRevision !== undefined
        ? { party, approving_revision: approvingRevision }
        : { party };
    const job = await request<Job>(`/api/jobs/${id}/approve`, {
      method: "POST",
      body: JSON.stringify(body),
    });
    return normalizeJobMedia(job);
  },

  async listKarigars() {
    return request<KarigarSummary[]>("/api/karigars");
  },

  async getKarigar(id: number) {
    const profile = await request<KarigarProfile>(`/api/karigars/${id}`);
    return {
      ...profile,
      kari_kosh: {
        ...profile.kari_kosh,
        recent_jobs: profile.kari_kosh.recent_jobs.map(normalizeJobMedia),
      },
    };
  },

  async getKarigarLedger(id: number) {
    return request<LedgerEventOut[]>(`/api/karigars/${id}/ledger`);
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
