"use client";

import { ArrowLeft, Smartphone } from "lucide-react";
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
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-4 sm:px-6">
          <div className="flex items-center gap-3">
            <Link
              href="/"
              className="inline-flex min-h-10 items-center gap-1.5 rounded-lg border border-muslin-200 px-3 text-xs font-semibold text-ink-600 hover:text-ink-900"
            >
              <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Roles</span>
            </Link>
            <div>
              <h1 className="text-lg font-bold text-ink-900">SwarnaSetu · Jeweller Counter</h1>
              <p className="text-xs text-ink-600">
                Lakshmi Jewellers · {IS_MOCK_MODE ? "Demo Mock Mode" : "Live FastAPI"}
              </p>
            </div>
          </div>

          <Link
            href="/karigar"
            className="inline-flex min-h-10 items-center gap-2 rounded-lg bg-velvet-950 px-3.5 text-xs font-semibold text-white hover:bg-velvet-900"
          >
            <Smartphone className="h-3.5 w-3.5 text-gold-400" aria-hidden="true" />
            <span>Switch to Karigar Mobile</span>
          </Link>
        </div>
      </header>

      <main className="mx-auto max-w-7xl px-4 py-6 sm:px-6">
        {(karigarsError || jobsError) && (
          <div className="mb-6">
            <Notice tone="error" title="Could not load counter data">
              Check that the backend is running at <code className="font-mono">{API_BASE_URL}</code> or
              enable <code className="font-mono">NEXT_PUBLIC_API_MODE=mock</code>.
            </Notice>
          </div>
        )}

        {/* Mobile: Tracker first; Desktop (lg+): Issue Form left, Order Tracker right */}
        <div className="grid gap-6 lg:grid-cols-12">
          <div className="order-2 lg:order-1 lg:col-span-5">
            {karigars.length > 0 ? (
              <IssueJobForm karigars={karigars} onIssued={() => void mutate()} />
            ) : (
              <div className="h-96 animate-pulse rounded-2xl border border-muslin-200 bg-white" />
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
