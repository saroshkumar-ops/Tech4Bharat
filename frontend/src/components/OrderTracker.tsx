"use client";

import { useRouter } from "next/navigation";
import { useMemo, useState } from "react";
import { AgentInvestigationCard } from "@/components/AgentInvestigationCard";
import { MilestoneStepper } from "@/components/MilestoneStepper";
import { ReconciliationCard } from "@/components/ReconciliationCard";
import { ReturnForm } from "@/components/ReturnForm";
import { Button } from "@/components/ui/Button";
import { Notice } from "@/components/ui/Notice";
import { StatusPill } from "@/components/ui/StatusPill";
import { api, ApiError } from "@/lib/api";
import { formatDueLabel, shortHash } from "@/lib/format";
import { parseGrams, type Milligrams } from "@/lib/mg";
import { formatInr, parseRupees, type Paise } from "@/lib/money";
import type { Job, JobStatus, SettlementResult } from "@/lib/types";

type FilterKey = "ALL" | JobStatus;

const FILTERS: Array<{ key: FilterKey; label: string }> = [
  { key: "ALL", label: "All" },
  { key: "PENDING_KARIGAR_SIGN", label: "Waiting" },
  { key: "IN_PROGRESS", label: "At Bench" },
  { key: "PENDING_SETTLEMENT_APPROVAL", label: "Approval" },
  { key: "SETTLED", label: "Settled" },
  { key: "DISPUTE_FLAGGED", label: "Disputed" },
];

export function OrderTracker({
  jobs,
  isLoading,
  onMutated,
}: {
  jobs: Job[];
  isLoading: boolean;
  onMutated: () => void;
}) {
  const router = useRouter();
  const [filter, setFilter] = useState<FilterKey>("ALL");
  const [expandedReturnId, setExpandedReturnId] = useState<string | null>(null);
  const [latestResults, setLatestResults] = useState<Record<string, SettlementResult>>({});
  const [approvingId, setApprovingId] = useState<string | null>(null);
  const [acceptVarianceByJob, setAcceptVarianceByJob] = useState<Record<string, boolean>>({});
  const [actionError, setActionError] = useState<string | null>(null);

  const sortedJobs = useMemo(() => {
    const filtered = filter === "ALL" ? jobs : jobs.filter((j) => j.status === filter);
    return [...filtered].sort((a, b) => {
      if (!a.due_date && !b.due_date) return 0;
      if (!a.due_date) return 1;
      if (!b.due_date) return -1;
      return new Date(a.due_date).getTime() - new Date(b.due_date).getTime();
    });
  }, [jobs, filter]);

  const counts = useMemo(() => {
    const map: Record<string, number> = { ALL: jobs.length };
    for (const j of jobs) {
      map[j.status] = (map[j.status] ?? 0) + 1;
    }
    return map;
  }, [jobs]);

  const handleJewellerApprove = async (
    jobId: string,
    returnRevision?: number,
    acceptVariance = false,
  ) => {
    setApprovingId(jobId);
    setActionError(null);
    try {
      await api.approveSettlement(jobId, "jeweller", returnRevision ?? 1, acceptVariance);
      onMutated();
    } catch (err) {
      setActionError(err instanceof ApiError ? err.message : "Could not approve settlement.");
    } finally {
      setApprovingId(null);
    }
  };

  return (
    <section className="rounded-lg border border-muslin-200 bg-white">
      {/* Header + Underline Tabs */}
      <div className="border-b border-muslin-200 px-5 pt-4">
        <div className="flex items-center justify-between gap-2 pb-3">
          <h2 className="text-base font-bold text-ink-900">Job-Work Ledger</h2>
          <span className="text-xs tabular-nums text-ink-600">{jobs.length} orders</span>
        </div>

        <div className="flex gap-4 overflow-x-auto" role="tablist" aria-label="Filter orders">
          {FILTERS.map((f) => {
            const active = filter === f.key;
            const count = counts[f.key] ?? 0;
            return (
              <button
                key={f.key}
                type="button"
                role="tab"
                aria-selected={active}
                onClick={() => setFilter(f.key)}
                className={`shrink-0 border-b-2 pb-2.5 text-xs font-semibold transition-colors cursor-pointer ${
                  active
                    ? "border-ink-900 text-ink-900"
                    : "border-transparent text-ink-600 hover:text-ink-900"
                }`}
              >
                {f.label} <span className="tabular-nums opacity-70">({count})</span>
              </button>
            );
          })}
        </div>
      </div>

      {actionError && (
        <div className="p-4">
          <Notice tone="error">{actionError}</Notice>
        </div>
      )}

      {isLoading && jobs.length === 0 && (
        <div className="space-y-2 p-5" aria-busy="true">
          <div className="h-20 animate-pulse rounded bg-muslin-50" />
          <div className="h-20 animate-pulse rounded bg-muslin-50" />
        </div>
      )}

      {!isLoading && sortedJobs.length === 0 && (
        <p className="p-6 text-sm text-ink-600">
          No orders in this filter. Issue gold on the left to start tracking.
        </p>
      )}

      {/* Flat Hairline Ledger Rows */}
      <div className="divide-y divide-muslin-200">
        {sortedJobs.map((job) => {
          const issuedMg = (parseGrams(job.issued_weight_g) ?? 0) as Milligrams;
          const ghatMg = (parseGrams(job.agreed_ghat_g) ?? 0) as Milligrams;
          const wagePaise = (parseRupees(job.piece_rate_wage) ?? 0) as Paise;
          const showResult =
            job.status === "PENDING_SETTLEMENT_APPROVAL" ||
            job.status === "SETTLED" ||
            job.status === "DISPUTE_FLAGGED" ||
            Boolean(latestResults[job.id]);

          const ornamentMg = (parseGrams(job.returned_ornament_g ?? "0") ?? 0) as Milligrams;
          const scrapMg = (parseGrams(job.returned_scrap_g ?? "0") ?? 0) as Milligrams;
          const varianceMg = (parseGrams((job.variance_g ?? "0").replace(/^\+/, "").replace(/^-/, "")) ??
            0) as Milligrams;
          const signedVarianceMg = (job.variance_g?.startsWith("-")
            ? -varianceMg
            : varianceMg) as Milligrams;

          return (
            <article key={job.id} className="p-5 space-y-3">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="space-y-1">
                  <div className="flex flex-wrap items-center gap-3">
                    <h3 className="text-sm font-bold text-ink-900">
                      {job.karigar_name ?? `Karigar #${job.karigar_id}`} · {job.ornament_type}
                    </h3>
                    <StatusPill status={job.status} />
                  </div>
                  <p className="text-xs text-ink-600">
                    {job.purity_karat} · Ghat {job.agreed_ghat_pct}% ({job.agreed_ghat_g} g) · Wage{" "}
                    {formatInr(wagePaise)} · {formatDueLabel(job.due_date)}
                  </p>
                  <p className="flex items-center gap-3 font-mono text-[11px] text-ink-600">
                    <span>Issue hash {shortHash(job.issue_hash, 8)}</span>
                    <button
                      type="button"
                      onClick={() => {
                        if (typeof window !== "undefined") {
                          window.localStorage.setItem(
                            "swarnasetu_karigar_id",
                            String(job.karigar_id),
                          );
                        }
                        router.push("/karigar");
                      }}
                      className="font-sans font-semibold text-ink-900 underline underline-offset-2 hover:text-gold-700 cursor-pointer"
                    >
                      View as {job.karigar_name ?? `Karigar #${job.karigar_id}`} →
                    </button>
                  </p>
                </div>

                <div className="text-right">
                  <p className="rounded-md bg-velvet-950 px-3 py-1.5 text-base font-semibold tabular-nums text-gold-400">
                    {job.issued_weight_g} <span className="text-xs font-normal text-velvet-200">g</span>
                  </p>
                </div>
              </div>

              <MilestoneStepper current={job.milestone} />

              {(job.status === "IN_PROGRESS" || job.status === "DISPUTE_FLAGGED") &&
                expandedReturnId !== job.id && (
                <div className="pt-1">
                  <button
                    type="button"
                    onClick={() => setExpandedReturnId(job.id)}
                    className="inline-flex min-h-9 items-center rounded-md border border-ink-900 bg-white px-3 text-xs font-semibold text-ink-900 hover:bg-muslin-50 cursor-pointer"
                  >
                    {job.status === "DISPUTE_FLAGGED" ? "Record Corrected Return" : "Record Return"}
                  </button>
                </div>
              )}

              {expandedReturnId === job.id && (
                <ReturnForm
                  job={job}
                  onSubmitted={(result) => {
                    setLatestResults((prev) => ({ ...prev, [job.id]: result }));
                    setExpandedReturnId(null);
                    onMutated();
                  }}
                  onCancel={() => setExpandedReturnId(null)}
                />
              )}

              {showResult && job.returned_ornament_g && (
                <div className="space-y-2.5 pt-1">
                  <ReconciliationCard
                    mode="result"
                    issuedMg={issuedMg}
                    ornamentMg={ornamentMg}
                    scrapMg={scrapMg}
                    ghatMg={ghatMg}
                    varianceMg={signedVarianceMg}
                    outcome={job.status === "DISPUTE_FLAGGED" ? "DISPUTE_FLAGGED" : "BALANCED"}
                    wageFormatted={formatInr(wagePaise)}
                    karigarName={job.karigar_name ?? `Karigar #${job.karigar_id}`}
                    jewellerApproved={Boolean(job.jeweller_approved_at)}
                    karigarApproved={Boolean(job.karigar_approved_at)}
                    receiptHash={job.settlement_hash}
                    scalePhotoUrl={job.scale_photo_path}
                  />

                  {job.status === "PENDING_SETTLEMENT_APPROVAL" && !job.jeweller_approved_at && (
                    <Button
                      variant="confirm"
                      loading={approvingId === job.id}
                      onClick={() => void handleJewellerApprove(job.id, job.return_revision)}
                    >
                      Approve Settlement
                    </Button>
                  )}

                  {job.status === "DISPUTE_FLAGGED" && (
                    <>
                      <AgentInvestigationCard
                        jobId={job.id}
                        actorRole="jeweller"
                        onRunUpdated={onMutated}
                      />
                      {!job.jeweller_approved_at && (
                        <div className="rounded-lg border border-saffron-700/25 bg-saffron-100/50 p-3 space-y-2.5">
                          <label className="flex items-start gap-2 text-xs text-ink-900 cursor-pointer">
                            <input
                              type="checkbox"
                              className="mt-0.5 h-4 w-4 accent-saffron-700"
                              checked={Boolean(acceptVarianceByJob[job.id])}
                              onChange={(e) =>
                                setAcceptVarianceByJob((prev) => ({
                                  ...prev,
                                  [job.id]: e.target.checked,
                                }))
                              }
                            />
                            <span>
                              Accept flagged weight variance (rev {job.return_revision ?? 1}) and
                              approve settlement as-is.
                            </span>
                          </label>
                          <Button
                            variant="confirm"
                            size="md"
                            disabled={!acceptVarianceByJob[job.id]}
                            loading={approvingId === job.id}
                            onClick={() =>
                              void handleJewellerApprove(job.id, job.return_revision, true)
                            }
                          >
                            Approve Settlement with Variance
                          </Button>
                        </div>
                      )}
                    </>
                  )}
                </div>
              )}
            </article>
          );
        })}
      </div>
    </section>
  );
}
