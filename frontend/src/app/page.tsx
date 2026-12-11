"use client";

import { ArrowUpRight } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Notice } from "@/components/ui/Notice";
import { ScaleReadout } from "@/components/ui/ScaleReadout";
import { API_BASE_URL, IS_MOCK_MODE } from "@/lib/api";
import { useKarigars } from "@/lib/hooks";
import type { Milligrams } from "@/lib/mg";

const KARIGAR_STORAGE_KEY = "swarnasetu_karigar_id";

const LANG_NATIVE: Record<string, string> = {
  KN: "ಕನ್ನಡ",
  HI: "हिन्दी",
  TE: "తెలుగు",
};

export default function HomePage() {
  const router = useRouter();
  const { data: karigars, error, isLoading } = useKarigars();

  const selectKarigar = (karigarId: number) => {
    if (typeof window !== "undefined") {
      window.localStorage.setItem(KARIGAR_STORAGE_KEY, String(karigarId));
    }
    router.push("/karigar");
  };

  return (
    <main className="min-h-screen bg-muslin-50 text-ink-900">
      <div className="mx-auto max-w-4xl px-5 py-10 sm:py-16">
        {/* Top bar */}
        <div className="flex items-center justify-between border-b border-muslin-200 pb-4 text-xs text-ink-600">
          <span className="font-semibold text-ink-900">SwarnaSetu</span>
          <span>{IS_MOCK_MODE ? "Mock Ledger" : "Live Server"}</span>
        </div>

        {/* Masthead + Physical Scale Display */}
        <header className="flex flex-col justify-between gap-8 border-b border-muslin-200 py-10 sm:flex-row sm:items-center">
          <div className="max-w-md space-y-2">
            <h1 className="text-3xl font-bold tracking-tight text-ink-900 sm:text-4xl">
              Gold in, gold out.
            </h1>
            <p className="text-base leading-relaxed text-ink-600">
              Shared job-work ledger for jewellers and karigars. Every milligram weighed,
              spoken, and co-signed.
            </p>
          </div>

          <ScaleReadout label="Digital Scale" valueMg={54250 as Milligrams} size="lg" />
        </header>

        {error && (
          <div className="mt-6">
            <Notice tone="error" title="Backend unreachable">
              Cannot reach <code className="font-mono">{API_BASE_URL}</code>. Start FastAPI or
              set <code className="font-mono">NEXT_PUBLIC_API_MODE=mock</code>.
            </Notice>
          </div>
        )}

        {/* Two clean ledger sections — no puffy SaaS cards */}
        <div className="mt-8 grid gap-10 sm:grid-cols-2">
          {/* Jeweller Entry */}
          <section className="space-y-4">
            <div className="border-b border-muslin-200 pb-2">
              <h2 className="text-sm font-bold text-ink-900">Jeweller Counter</h2>
              <p className="text-xs text-ink-600">Lakshmi Jewellers · Issue &amp; reconcile</p>
            </div>

            <Link
              href="/jeweller"
              className="group flex min-h-14 items-center justify-between border border-ink-900 bg-velvet-950 px-4 py-3 text-sm font-semibold text-white rounded-lg transition-colors hover:bg-velvet-900"
            >
              <span>Open Counter Ledger</span>
              <ArrowUpRight className="h-4 w-4 text-gold-400" aria-hidden="true" />
            </Link>

            <p className="text-xs leading-relaxed text-ink-600">
              Scan scale &amp; paper chit, verify craft ghat limits, track workshop stages, and
              settle returns within ±5 mg.
            </p>
          </section>

          {/* Karigar Directory */}
          <section className="space-y-4">
            <div className="border-b border-muslin-200 pb-2">
              <h2 className="text-sm font-bold text-ink-900">Karigar Account</h2>
              <p className="text-xs text-ink-600">Select your name to open workshop view</p>
            </div>

            <div className="divide-y divide-muslin-200 border border-muslin-200 bg-white rounded-lg">
              {isLoading && (
                <div className="space-y-2 p-4" aria-busy="true">
                  <div className="h-10 animate-pulse rounded bg-muslin-50" />
                  <div className="h-10 animate-pulse rounded bg-muslin-50" />
                </div>
              )}

              {karigars?.map((k) => (
                <button
                  key={k.id}
                  type="button"
                  onClick={() => selectKarigar(k.id)}
                  className="flex min-h-14 w-full items-center justify-between px-4 py-2.5 text-left transition-colors hover:bg-muslin-50 cursor-pointer"
                >
                  <div>
                    <span className="text-sm font-semibold text-ink-900">{k.name}</span>
                    <span className="ml-2 text-xs text-ink-600">
                      {k.village ?? k.phone} · {LANG_NATIVE[k.preferred_language] ?? k.preferred_language}
                    </span>
                  </div>
                  <span className="text-xs font-semibold tabular-nums text-gold-700">
                    {k.kari_kosh_score}/100 →
                  </span>
                </button>
              ))}
            </div>
          </section>
        </div>
      </div>
    </main>
  );
}
