"use client";

import { ArrowRight, Scale, ShieldCheck, Smartphone, Store } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { Notice } from "@/components/ui/Notice";
import { ScaleReadout } from "@/components/ui/ScaleReadout";
import { API_BASE_URL, IS_MOCK_MODE } from "@/lib/api";
import { useKarigars } from "@/lib/hooks";
import type { Milligrams } from "@/lib/mg";

const KARIGAR_STORAGE_KEY = "swarnasetu_karigar_id";

const LANG_LABEL: Record<string, string> = {
  KN: "ಕನ್ನಡ · Kannada",
  HI: "हिन्दी · Hindi",
  TE: "తెలుగు · Telugu",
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
      <div className="mx-auto flex max-w-5xl flex-col gap-10 px-4 py-10 sm:px-6 lg:py-14">
        {/* Bench Header + Signature Scale Readout */}
        <header className="flex flex-col items-start justify-between gap-6 border-b border-muslin-200 pb-8 sm:flex-row sm:items-end">
          <div className="max-w-xl space-y-3">
            <div className="inline-flex items-center gap-2 rounded-full border border-muslin-200 bg-white px-3 py-1 text-xs font-semibold text-ink-600">
              <Scale className="h-3.5 w-3.5 text-gold-700" aria-hidden="true" />
              <span>SwarnaSetu · PS 2.2 JewelTech</span>
              <span className="text-muslin-200">|</span>
              <span>{IS_MOCK_MODE ? "Demo Mock Mode" : "Live API"}</span>
            </div>
            <h1 className="text-3xl font-bold tracking-tight text-ink-900 sm:text-4xl">
              Gold in, gold out, every milligram agreed.
            </h1>
            <p className="text-base text-ink-600">
              A shared job-work ledger for jewellers and karigars—scale vision, fair ghat bounds,
              vernacular voice sign-off, and dual-party settlement.
            </p>
          </div>

          <ScaleReadout label="Bench Reference" valueMg={54250 as Milligrams} size="lg" />
        </header>

        {error && (
          <Notice tone="error" title="Backend unreachable">
            Cannot reach the SwarnaSetu server at <code className="font-mono">{API_BASE_URL}</code>
            . Start the FastAPI backend or set{" "}
            <code className="font-mono">NEXT_PUBLIC_API_MODE=mock</code>.
          </Notice>
        )}

        {/* Two Primary Role Choices */}
        <section aria-label="Choose portal" className="grid gap-6 lg:grid-cols-2">
          {/* Jeweller Counter Card */}
          <div className="flex flex-col justify-between rounded-2xl border border-muslin-200 bg-white p-6 shadow-xs">
            <div className="space-y-4">
              <div className="flex items-center gap-3">
                <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-muslin-50 text-ink-900 border border-muslin-200">
                  <Store className="h-5 w-5" aria-hidden="true" />
                </div>
                <div>
                  <h2 className="text-xl font-bold text-ink-900">Jeweller Counter</h2>
                  <p className="text-sm text-ink-600">Lakshmi Jewellers · Chickpet</p>
                </div>
              </div>

              <p className="text-sm leading-relaxed text-ink-600">
                Scan digital scale &amp; order chit, verify craft wastage against fair bands,
                track active bench orders, and reconcile finished pieces + hawa scrap.
              </p>
            </div>

            <div className="mt-6 pt-4 border-t border-muslin-200">
              <Link
                href="/jeweller"
                className="inline-flex min-h-12 w-full items-center justify-between rounded-xl bg-velvet-950 px-5 text-sm font-semibold text-white transition-colors hover:bg-velvet-900"
              >
                <span>Open Jeweller Counter</span>
                <ArrowRight className="h-4 w-4" aria-hidden="true" />
              </Link>
            </div>
          </div>

          {/* Karigar Mobile Selection Card */}
          <div className="flex flex-col justify-between rounded-2xl border border-velvet-700 bg-velvet-900 p-6 text-white shadow-xs">
            <div className="space-y-4">
              <div className="flex items-center gap-3">
                <div className="flex h-11 w-11 items-center justify-center rounded-xl bg-velvet-950 text-gold-400 border border-velvet-700">
                  <Smartphone className="h-5 w-5" aria-hidden="true" />
                </div>
                <div>
                  <h2 className="text-xl font-bold text-white">Karigar Mobile View</h2>
                  <p className="text-sm text-velvet-200">
                    High-contrast workshop view · Voice contract &amp; KariKosh
                  </p>
                </div>
              </div>

              <div className="space-y-2.5 pt-1">
                {isLoading && (
                  <div className="space-y-2.5" aria-busy="true">
                    {[1, 2, 3].map((idx) => (
                      <div
                        key={idx}
                        className="h-16 w-full animate-pulse rounded-xl bg-velvet-950/70"
                      />
                    ))}
                  </div>
                )}

                {karigars?.map((k) => (
                  <button
                    key={k.id}
                    type="button"
                    onClick={() => selectKarigar(k.id)}
                    className="flex min-h-16 w-full items-center justify-between rounded-xl border border-velvet-700 bg-velvet-950 px-4 py-3 text-left transition-colors hover:border-gold-400 cursor-pointer"
                  >
                    <div>
                      <p className="text-base font-semibold text-white">{k.name}</p>
                      <p className="text-xs text-velvet-200">
                        {k.village ?? k.phone} · {LANG_LABEL[k.preferred_language] ?? k.preferred_language}
                      </p>
                    </div>
                    <div className="flex items-center gap-3">
                      <span className="rounded-lg border border-velvet-700 bg-velvet-900 px-2.5 py-1 text-xs font-semibold tabular-nums text-gold-400">
                        KariKosh {k.kari_kosh_score}
                      </span>
                      <ArrowRight className="h-4 w-4 text-velvet-200" aria-hidden="true" />
                    </div>
                  </button>
                ))}
              </div>
            </div>

            <p className="mt-5 flex items-center gap-2 text-xs text-velvet-200">
              <ShieldCheck className="h-4 w-4 text-verdigris-300 shrink-0" aria-hidden="true" />
              <span>Demo mode: choose who you are — full account access, no login needed.</span>
            </p>
          </div>
        </section>
      </div>
    </main>
  );
}
