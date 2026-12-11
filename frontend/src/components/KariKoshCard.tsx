"use client";

import { Check, CheckCircle2, Copy, ShieldCheck, TriangleAlert } from "lucide-react";
import { useState } from "react";
import { formatDateTime, shortHash } from "@/lib/format";
import { useT } from "@/lib/i18n";
import type { KariKoshSummary, Language } from "@/lib/types";

export function KariKoshCard({
  kosh,
  language,
}: {
  kosh: KariKoshSummary;
  language: Language;
}) {
  const t = useT(language);
  const [copiedId, setCopiedId] = useState<string | null>(null);

  const copyReceipt = (jobId: string, hash: string) => {
    void navigator.clipboard?.writeText(hash);
    setCopiedId(jobId);
    setTimeout(() => setCopiedId(null), 1800);
  };

  return (
    <section className="space-y-4">
      {/* Score Card */}
      <div className="rounded-2xl border border-velvet-700 bg-velvet-900 p-6 text-white space-y-4">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <p className="text-sm font-semibold text-velvet-200" lang={language.toLowerCase()}>
              {t("passport")}
            </p>
            <p className="mt-1 text-base text-velvet-200">
              A verified record of your finished work.
            </p>
          </div>
          <span className="inline-flex items-center gap-1.5 rounded-full border border-gold-400/40 bg-velvet-950 px-3 py-1 text-xs font-bold text-gold-400">
            <ShieldCheck className="h-4 w-4" aria-hidden="true" />
            <span>{kosh.loan_readiness}</span>
          </span>
        </div>

        <div className="flex items-baseline gap-2 rounded-xl border border-velvet-700 bg-velvet-950 px-5 py-4">
          <span className="text-5xl font-bold tabular-nums text-gold-400">{kosh.score}</span>
          <span className="text-lg font-medium text-velvet-200">/ 100</span>
        </div>

        <div className="grid grid-cols-3 gap-3 text-center">
          <div className="rounded-xl border border-velvet-700 bg-velvet-950 p-3">
            <p className="text-xl font-bold tabular-nums text-white">{kosh.jobs_completed}</p>
            <p className="text-xs text-velvet-200">Completed</p>
          </div>
          <div className="rounded-xl border border-velvet-700 bg-velvet-950 p-3">
            <p className="text-xl font-bold tabular-nums text-verdigris-300">
              {kosh.jobs_disputed}
            </p>
            <p className="text-xs text-velvet-200">Disputed</p>
          </div>
          <div className="rounded-xl border border-velvet-700 bg-velvet-950 p-3">
            <p className="text-xl font-bold tabular-nums text-white">{kosh.on_time_rate}%</p>
            <p className="text-xs text-velvet-200">On-Time</p>
          </div>
        </div>
      </div>

      {/* Verified Work History */}
      <div className="rounded-2xl border border-velvet-700 bg-velvet-900 p-5 text-white space-y-3">
        <h3 className="text-base font-bold text-white">Verified Work Ledger</h3>

        {kosh.recent_jobs.length === 0 && (
          <p className="text-sm text-velvet-200">
            Your passport grows with every job settled by both of you.
          </p>
        )}

        <div className="space-y-2.5">
          {kosh.recent_jobs.map((job) => {
            const isDisputed = job.status === "DISPUTE_FLAGGED";
            const hash = job.settlement_hash ?? job.issue_hash;
            return (
              <div
                key={job.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-velvet-700 bg-velvet-950 px-3.5 py-3 text-sm"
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
                  className="inline-flex min-h-9 items-center gap-1.5 rounded-lg border border-velvet-700 bg-velvet-900 px-2.5 font-mono text-xs text-velvet-200 hover:border-gold-400 cursor-pointer"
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

        <p className="pt-1 text-xs text-velvet-200">
          You can show this verified record to a bank or loan officer.
        </p>
      </div>
    </section>
  );
}
