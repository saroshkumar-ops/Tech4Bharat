"use client";

import { Check, CheckCircle2, Copy, TriangleAlert } from "lucide-react";
import { useState } from "react";
import { formatDateTime, shortHash } from "@/lib/format";
import { useT } from "@/lib/i18n";
import type { KariKoshSummary, LedgerEventOut, UiLanguage } from "@/lib/types";

export function KariKoshCard({
  kosh,
  ledger = [],
  language,
}: {
  kosh: KariKoshSummary;
  ledger?: LedgerEventOut[];
  language: UiLanguage;
}) {
  const t = useT(language);
  const [copiedId, setCopiedId] = useState<string | null>(null);

  const copyReceipt = (jobId: string, hash: string) => {
    void navigator.clipboard?.writeText(hash);
    setCopiedId(jobId);
    setTimeout(() => setCopiedId(null), 1800);
  };

  return (
    <section className="space-y-6">
      {/* Score Header */}
      <div className="border-b border-velvet-700 pb-5 space-y-4">
        <div className="flex items-baseline justify-between gap-4">
          <div>
            <p className="text-sm font-semibold text-velvet-200" lang={language.toLowerCase()}>
              {t("passport")}
            </p>
            <p className="mt-0.5 text-sm text-velvet-200">
              A verified record of your finished work.
            </p>
          </div>
          <span className="text-xs font-bold tracking-wide text-gold-400">
            {kosh.loan_readiness}
          </span>
        </div>

        <div className="flex items-baseline gap-2">
          <span className="text-6xl font-bold tabular-nums text-gold-400">{kosh.score}</span>
          <span className="text-lg text-velvet-200">/ 100</span>
        </div>

        <div className="grid grid-cols-3 divide-x divide-velvet-700 border border-velvet-700 bg-velvet-900 rounded-lg text-center">
          <div className="py-3">
            <p className="text-lg font-bold tabular-nums text-white">{kosh.jobs_completed}</p>
            <p className="text-xs text-velvet-200">Completed</p>
          </div>
          <div className="py-3">
            <p className="text-lg font-bold tabular-nums text-verdigris-300">
              {kosh.jobs_disputed}
            </p>
            <p className="text-xs text-velvet-200">Disputed</p>
          </div>
          <div className="py-3">
            <p className="text-lg font-bold tabular-nums text-white">{kosh.on_time_rate}%</p>
            <p className="text-xs text-velvet-200">On-Time</p>
          </div>
        </div>
      </div>

      {/* Verified Work Ledger */}
      <div className="space-y-3">
        <h3 className="text-sm font-bold text-white">Verified Work Ledger</h3>

        {kosh.recent_jobs.length === 0 && (
          <p className="text-sm text-velvet-200">
            Your passport grows with every job settled by both of you.
          </p>
        )}

        <div className="divide-y divide-velvet-700 border border-velvet-700 bg-velvet-900 rounded-lg">
          {kosh.recent_jobs.map((job) => {
            const isDisputed = job.status === "DISPUTE_FLAGGED";
            const hash = job.settlement_hash ?? job.issue_hash;
            return (
              <div
                key={job.id}
                className="flex flex-wrap items-center justify-between gap-2 px-4 py-3 text-sm"
              >
                <div className="space-y-0.5">
                  <div className="flex items-center gap-2 font-semibold text-white">
                    {isDisputed ? (
                      <TriangleAlert className="h-4 w-4 text-madder-300 shrink-0" aria-hidden="true" />
                    ) : (
                      <CheckCircle2 className="h-4 w-4 text-verdigris-300 shrink-0" aria-hidden="true" />
                    )}
                    <span>{job.ornament_type}</span>
                    <span className="tabular-nums text-gold-400">({job.issued_weight_g} g)</span>
                  </div>
                  <p className="text-xs text-velvet-200">
                    {formatDateTime(job.updated_at)} · {job.status}
                  </p>
                </div>

                <button
                  type="button"
                  onClick={() => copyReceipt(job.id, hash)}
                  className="inline-flex min-h-8 items-center gap-1.5 rounded border border-velvet-700 bg-velvet-950 px-2.5 font-mono text-xs text-velvet-200 hover:border-gold-400 cursor-pointer"
                >
                  <span>{shortHash(hash, 8)}</span>
                  {copiedId === job.id ? (
                    <Check className="h-3.5 w-3.5 text-verdigris-300" />
                  ) : (
                    <Copy className="h-3.5 w-3.5" />
                  )}
                </button>
              </div>
            );
          })}
        </div>

        <p className="text-xs text-velvet-200">
          You can show this verified record to a bank or loan officer.
        </p>
      </div>

      {/* Immutable Hash-Chained Audit Trail */}
      {ledger.length > 0 && (
        <div className="space-y-2.5 pt-2">
          <h3 className="text-sm font-bold text-white">SHA-256 Hash-Chained Audit Events</h3>
          <div className="divide-y divide-velvet-700 border border-velvet-700 bg-velvet-900 rounded-lg">
            {ledger.map((ev) => (
              <div key={ev.id} className="px-4 py-2.5 text-xs space-y-1">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-gold-400">{ev.event_type}</span>
                  <span className="text-velvet-200">{formatDateTime(ev.created_at)}</span>
                </div>
                <p className="font-mono text-[11px] text-velvet-200">
                  prev {shortHash(ev.prev_hash, 6)} → hash {shortHash(ev.event_hash, 8)}
                </p>
              </div>
            ))}
          </div>
        </div>
      )}
    </section>
  );
}
