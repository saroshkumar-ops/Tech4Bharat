"use client";

import Link from "next/link";
import { useMemo } from "react";
import { IssueJobForm } from "@/components/IssueJobForm";
import { OrderTracker } from "@/components/OrderTracker";
import { Notice } from "@/components/ui/Notice";
import { API_BASE_URL, IS_MOCK_MODE, switchToMockMode } from "@/lib/api";
import { useJobs, useKarigars } from "@/lib/hooks";
import { formatGrams, parseGrams, sumMg, type Milligrams } from "@/lib/mg";

export default function JewellerPage() {
  const { data: karigars = [], error: karigarsError } = useKarigars();
  const { data: jobs = [], isLoading: jobsLoading, error: jobsError, mutate } = useJobs();

  const summary = useMemo(() => {
    const activeWeights: Milligrams[] = [];
    let awaitingSign = 0;
    let awaitingApproval = 0;
    for (const j of jobs) {
      if (j.status !== "SETTLED") {
        const mg = parseGrams(j.issued_weight_g);
        if (mg !== null) activeWeights.push(mg);
      }
      if (j.status === "PENDING_KARIGAR_SIGN") awaitingSign += 1;
      if (j.status === "PENDING_SETTLEMENT_APPROVAL") awaitingApproval += 1;
    }
    return {
      goldOutG: formatGrams(sumMg(...activeWeights)),
      awaitingSign,
      awaitingApproval,
    };
  }, [jobs]);

  return (
    <div className="min-h-screen bg-muslin-50 text-ink-900">
      <header className="border-b border-muslin-200 bg-white">
        <div className="mx-auto flex max-w-7xl items-center justify-between gap-3 px-4 py-3 sm:px-6">
          <div className="flex items-center gap-3 text-sm">
            <Link href="/" className="text-ink-600 hover:text-ink-900">
              ← Roles
            </Link>
            <span className="text-muslin-200">/</span>
            <h1 className="font-bold text-ink-900">Lakshmi Jewellers · Counter</h1>
            <span className="hidden text-xs text-ink-600 sm:inline">
              ({IS_MOCK_MODE ? "Mock" : "Live"})
            </span>
          </div>

          <Link
            href="/karigar"
            className="text-xs font-semibold text-ink-900 underline underline-offset-4 hover:text-gold-700"
          >
            Karigar View →
          </Link>
        </div>
      </header>

      <main className="mx-auto max-w-7xl px-4 py-6 sm:px-6">
        {(karigarsError || jobsError) && (
          <div className="mb-5">
            <Notice tone="error" title="Could not load counter data">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span>
                  Check backend at <code className="font-mono">{API_BASE_URL}</code> or switch to
                  mock mode.
                </span>
                <button
                  type="button"
                  onClick={switchToMockMode}
                  className="rounded border border-madder-700 px-2.5 py-1 text-xs font-semibold text-madder-700 hover:bg-madder-100 cursor-pointer"
                >
                  Use Demo Mock Mode
                </button>
              </div>
            </Notice>
          </div>
        )}

        {/* Compact Counter Summary Strip */}
        <div className="mb-5 grid grid-cols-3 divide-x divide-muslin-200 rounded-lg border border-muslin-200 bg-white text-sm">
          <div className="px-4 py-2.5">
            <p className="text-xs text-ink-600">Gold Out on Bench</p>
            <p className="font-bold tabular-nums text-ink-900">{summary.goldOutG} g</p>
          </div>
          <div className="px-4 py-2.5">
            <p className="text-xs text-ink-600">Awaiting Sign-Off</p>
            <p className="font-bold tabular-nums text-ink-900">{summary.awaitingSign}</p>
          </div>
          <div className="px-4 py-2.5">
            <p className="text-xs text-ink-600">Awaiting Approval</p>
            <p className="font-bold tabular-nums text-ink-900">{summary.awaitingApproval}</p>
          </div>
        </div>

        <div className="grid gap-6 lg:grid-cols-12">
          <div className="order-2 lg:order-1 lg:col-span-5">
            {karigars.length > 0 ? (
              <IssueJobForm karigars={karigars} onIssued={() => void mutate()} />
            ) : (
              <div className="h-80 animate-pulse rounded-lg border border-muslin-200 bg-white" />
            )}
          </div>

          <div className="order-1 lg:order-2 lg:col-span-7">
            <OrderTracker
              jobs={jobs}
              isLoading={jobsLoading}
              onMutated={() => void mutate()}
            />
          </div>
        </div>
      </main>
    </div>
  );
}
