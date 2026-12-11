"use client";

import { Calendar, CheckCircle2, Scale } from "lucide-react";
import { useMemo, useState } from "react";
import { MilestoneStepper } from "@/components/MilestoneStepper";
import { ReconciliationCard } from "@/components/ReconciliationCard";
import { ReturnForm } from "@/components/ReturnForm";
import { Button } from "@/components/ui/Button";
import { Notice } from "@/components/ui/Notice";
import { ScaleReadout } from "@/components/ui/ScaleReadout";
import { StatusPill } from "@/components/ui/StatusPill";
import { api, ApiError } from "@/lib/api";
import { formatDueLabel, shortHash } from "@/lib/format";
import { parseGrams, type Milligrams } from "@/lib/mg";
import { formatInr, parseRupees, type Paise } from "@/lib/money";
import type { Job, JobStatus, SettlementResult } from "@/lib/types";

type FilterKey = "ALL" | JobStatus;

const FILTERS: Array<{ key: FilterKey; label: string }> = [
  { key: "ALL", label: "All" },
  { key: "PENDING_KARIGAR_SIGN", label: "Waiting Sign" },
  { key: "IN_PROGRESS", label: "In Workshop" },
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
  const [filter, setFilter] = useState<FilterKey>("ALL");
  const [expandedReturnId, setExpandedReturnId] = useState<string | null>(null);
  const [latestResults, setLatestResults] = useState<Record<string, SettlementResult>>({});
  const [approvingId, setApprovingId] = useState<string | null>(null);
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

  const handleJewellerApprove = async (jobId: string) => {
    setApprovingId(jobId);
    setActionError(null);
    try {
      await api.approveSettlement(jobId, "jeweller");
      onMutated();
    } catch (err) {
      setActionError(err instanceof ApiError ? err.message : "Could not approve settlement.");
    } finally {
      setApprovingId(null);
    }
  };

  return (
    <section className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-lg font-bold text-ink-900">Active &amp; Settled Orders</h2>
        <span className="text-xs font-medium text-ink-600">{jobs.length} total orders</span>
      </div>

      {/* Filter Chips */}
      <div className="flex flex-wrap gap-2" role="tablist" aria-label="Filter orders by status">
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
              className={`inline-flex min-h-9 items-center gap-1.5 rounded-full border px-3 text-xs font-semibold transition-colors cursor-pointer ${
                active
                  ? "border-velvet-950 bg-velvet-950 text-white"
                  : "border-muslin-200 bg-white text-ink-600 hover:text-ink-900"
              }`}
            >
              <span>{f.label}</span>
              <span className={`tabular-nums ${active ? "text-gold-400" : "text-ink-600"}`}>
                {count}
              </span>
            </button>
          );
        })}
      </div>

      {actionError && <Notice tone="error">{actionError}</Notice>}

      {isLoading && jobs.length === 0 && (
        <div className="space-y-3" aria-busy="true">
          {[1, 2].map((i) => (
            <div key={i} className="h-36 animate-pulse rounded-2xl border border-muslin-200 bg-white" />
          ))}
        </div>
      )}

      {!isLoading && sortedJobs.length === 0 && (
        <Notice tone="info">No jobs in this view. Issue gold on the left to start tracking.</Notice>
      )}

      <div className="space-y-3">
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
            <article
              key={job.id}
              className="rounded-2xl border border-muslin-200 bg-white p-5 space-y-3 shadow-xs"
            >
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="space-y-1">
                  <div className="flex flex-wrap items-center gap-2">
                    <h3 className="text-base font-bold text-ink-900">{job.ornament_type}</h3>
                    <StatusPill status={job.status} />
                  </div>
                  <p className="text-xs text-ink-600">
                    Karigar:{" "}
                    <strong className="text-ink-900">
                      {job.karigar_name ?? `Karigar #${job.karigar_id}`}
                    </strong>{" "}
                    · {job.purity_karat} · Ghat {job.agreed_ghat_pct}% ({job.agreed_ghat_g} g) · Wage{" "}
                    {formatInr(wagePaise)}
                  </p>
                  <p className="flex items-center gap-3 text-xs text-ink-600">
                    <span className="inline-flex items-center gap-1">
                      <Calendar className="h-3.5 w-3.5" aria-hidden="true" />
                      {formatDueLabel(job.due_date)}
                    </span>
                    <span className="font-mono">Hash {shortHash(job.issue_hash, 8)}</span>
                  </p>
                </div>

                <ScaleReadout label="Issued" valueMg={issuedMg} size="sm" />
              </div>

              <MilestoneStepper current={job.milestone} />

              {job.status === "IN_PROGRESS" && expandedReturnId !== job.id && (
                <div className="flex justify-end pt-1">
                  <Button
                    variant="primary"
                    onClick={() => setExpandedReturnId(job.id)}
                    icon={<Scale className="h-4 w-4" />}
                  >
                    Record Return
                  </Button>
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
                    <div className="flex justify-end">
                      <Button
                        variant="confirm"
                        loading={approvingId === job.id}
                        onClick={() => void handleJewellerApprove(job.id)}
                        icon={<CheckCircle2 className="h-4 w-4" />}
                      >
                        Approve Settlement (Jeweller)
                      </Button>
                    </div>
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
