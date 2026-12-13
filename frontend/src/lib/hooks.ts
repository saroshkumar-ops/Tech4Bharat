"use client";

import { useEffect, useState } from "react";
import useSWR from "swr";
import { api } from "@/lib/api";
import { parseGrams } from "@/lib/mg";
import type { CraftType, PolicyCheck } from "@/lib/types";

export function useJobs(filter?: { karigarId?: number; status?: string }) {
  const key = ["jobs", filter?.karigarId ?? "all", filter?.status ?? "all"];
  return useSWR(key, () => api.listJobs(filter), {
    refreshInterval: 4000,
    revalidateOnFocus: true,
  });
}

export function useKarigars() {
  return useSWR("karigars", () => api.listKarigars());
}

export function useKarigarProfile(id: number | null) {
  return useSWR(id ? ["karigar", id] : null, () => (id ? api.getKarigar(id) : null), {
    refreshInterval: 4000,
  });
}

export function useKarigarLedger(id: number | null) {
  return useSWR(id ? ["karigar-ledger", id] : null, () => (id ? api.getKarigarLedger(id) : null));
}

export function useAgentRuns(
  jobId: string | null,
  actorRole: "jeweller" | "karigar",
  enabled = true,
) {
  return useSWR(
    jobId && enabled ? ["agent-runs", jobId, actorRole] : null,
    () => (jobId ? api.listAgentRuns(jobId, actorRole) : []),
    { refreshInterval: 4000 },
  );
}

export function useWastageCheck(craft: CraftType, pct: string, weight: string) {
  const [debounced, setDebounced] = useState({ craft, pct, weight });

  useEffect(() => {
    const timer = setTimeout(() => {
      setDebounced({ craft, pct, weight });
    }, 300);
    return () => clearTimeout(timer);
  }, [craft, pct, weight]);

  const validPct = /^\d{1,2}(?:\.\d{1,2})?$/.test(debounced.pct.trim());
  const validWeight = parseGrams(debounced.weight) !== null;
  const shouldFetch = validPct && validWeight;

  const key = shouldFetch
    ? ["wastage-check", debounced.craft, debounced.pct.trim(), debounced.weight.trim()]
    : null;

  return useSWR<PolicyCheck>(key, () =>
    api.checkWastage({
      craft_type: debounced.craft,
      wastage_pct: debounced.pct.trim(),
      issued_weight_g: debounced.weight.trim(),
    }),
  );
}
