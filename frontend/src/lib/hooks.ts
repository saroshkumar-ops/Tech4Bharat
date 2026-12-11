"use client";

import useSWR from "swr";
import { api } from "@/lib/api";

export function useJobs(filter?: { karigarId?: number; status?: string }) {
  const key = ["jobs", filter?.karigarId ?? "all", filter?.status ?? "all"];
  return useSWR(key, () => api.listJobs(filter), {
    revalidateOnFocus: true,
  });
}

export function useKarigars() {
  return useSWR("karigars", () => api.listKarigars());
}

export function useKarigarProfile(id: number | null) {
  return useSWR(id ? ["karigar", id] : null, () => (id ? api.getKarigar(id) : null));
}

export function useKarigarLedger(id: number | null) {
  return useSWR(id ? ["karigar-ledger", id] : null, () => (id ? api.getKarigarLedger(id) : null));
}
