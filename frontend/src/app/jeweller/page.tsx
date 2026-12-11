"use client";

import Link from "next/link";
import { IssueJobForm } from "@/components/IssueJobForm";
import { OrderTracker } from "@/components/OrderTracker";
import { Notice } from "@/components/ui/Notice";
import { API_BASE_URL, IS_MOCK_MODE } from "@/lib/api";
import { useJobs, useKarigars } from "@/lib/hooks";

export default function JewellerPage() {
  const { data: karigars = [], error: karigarsError } = useKarigars();
  const { data: jobs = [], isLoading: jobsLoading, error: jobsError, mutate } = useJobs();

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
              Check backend at <code className="font-mono">{API_BASE_URL}</code> or set{" "}
              <code className="font-mono">NEXT_PUBLIC_API_MODE=mock</code>.
            </Notice>
          </div>
        )}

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
