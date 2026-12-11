"use client";

import { ArrowLeft, Briefcase, CheckCircle2, ShieldCheck } from "lucide-react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useEffect, useMemo, useState } from "react";
import { AudioContract } from "@/components/AudioContract";
import { KariKoshCard } from "@/components/KariKoshCard";
import { MilestoneStepper } from "@/components/MilestoneStepper";
import { ReconciliationCard } from "@/components/ReconciliationCard";
import { Button } from "@/components/ui/Button";
import { Notice } from "@/components/ui/Notice";
import { ScaleReadout } from "@/components/ui/ScaleReadout";
import { api, ApiError } from "@/lib/api";
import { useJobs, useKarigarProfile } from "@/lib/hooks";
import { LANGUAGE_NAMES, useT } from "@/lib/i18n";
import { parseGrams, type Milligrams } from "@/lib/mg";
import { formatInr, parseRupees, type Paise } from "@/lib/money";
import type { Language, Milestone } from "@/lib/types";

const KARIGAR_STORAGE_KEY = "swarnasetu_karigar_id";
const LANG_STORAGE_KEY = "swarnasetu_lang_override";

export default function KarigarPage() {
  const router = useRouter();
  const [karigarId, setKarigarId] = useState<number | null>(null);
  const [tab, setTab] = useState<"jobs" | "passport">("jobs");
  const [langOverride, setLangOverride] = useState<Language | null>(null);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  useEffect(() => {
    const raw = window.localStorage.getItem(KARIGAR_STORAGE_KEY);
    if (!raw) {
      router.replace("/");
      return;
    }
    const parsed = Number(raw);
    if (!Number.isFinite(parsed) || parsed <= 0) {
      router.replace("/");
      return;
    }
    setKarigarId(parsed);

    const savedLang = window.localStorage.getItem(LANG_STORAGE_KEY);
    if (savedLang === "KN" || savedLang === "HI" || savedLang === "TE") {
      setLangOverride(savedLang);
    }
  }, [router]);

  const { data: profile, mutate: mutateProfile } = useKarigarProfile(karigarId);
  const { data: jobs = [], isLoading: jobsLoading, mutate: mutateJobs } = useJobs(
    karigarId ? { karigarId } : undefined,
  );

  const language: Language = langOverride ?? profile?.karigar.preferred_language ?? "KN";
  const t = useT(language);

  const switchLang = (next: Language) => {
    setLangOverride(next);
    window.localStorage.setItem(LANG_STORAGE_KEY, next);
  };

  const dues = useMemo(() => {
    let pending = 0;
    let paid = 0;
    for (const j of jobs) {
      const paise = parseRupees(j.piece_rate_wage) ?? 0;
      if (j.status === "SETTLED") paid += paise;
      else if (j.status !== "DISPUTE_FLAGGED") pending += paise;
    }
    return { pending: pending as Paise, paid: paid as Paise };
  }, [jobs]);

  const pendingSign = jobs.filter((j) => j.status === "PENDING_KARIGAR_SIGN");
  const awaitingApproval = jobs.filter((j) => j.status === "PENDING_SETTLEMENT_APPROVAL");
  const inProgress = jobs.filter((j) => j.status === "IN_PROGRESS");
  const completedOrDisputed = jobs.filter(
    (j) => j.status === "SETTLED" || j.status === "DISPUTE_FLAGGED",
  );

  const refreshAll = async () => {
    await Promise.all([mutateJobs(), mutateProfile()]);
  };

  const handleConfirm = async (jobId: string, method: "tap" | "voice", transcript?: string) => {
    setErrorMsg(null);
    try {
      await api.confirmJob(jobId, { method, voice_transcript: transcript });
      await refreshAll();
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Could not confirm order.");
    }
  };

  const handleAdvanceMilestone = async (jobId: string, next: Milestone) => {
    setBusyId(jobId);
    setErrorMsg(null);
    try {
      await api.advanceMilestone(jobId, next);
      await refreshAll();
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Could not update workshop stage.");
    } finally {
      setBusyId(null);
    }
  };

  const handleApproveSettlement = async (jobId: string) => {
    setBusyId(jobId);
    setErrorMsg(null);
    try {
      await api.approveSettlement(jobId, "karigar");
      await refreshAll();
    } catch (err) {
      setErrorMsg(err instanceof ApiError ? err.message : "Could not approve settlement.");
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="min-h-screen bg-velvet-950 pb-24 text-white">
      {/* Top Bar */}
      <header className="border-b border-velvet-700 bg-velvet-900">
        <div className="mx-auto flex max-w-2xl flex-wrap items-center justify-between gap-3 px-4 py-3.5">
          <div className="flex items-center gap-3">
            <Link
              href="/"
              className="inline-flex min-h-10 items-center gap-1.5 rounded-lg border border-velvet-700 bg-velvet-950 px-3 text-xs font-semibold text-velvet-200 hover:border-gold-400"
            >
              <ArrowLeft className="h-3.5 w-3.5" aria-hidden="true" />
              <span>Switch</span>
            </Link>
            <div>
              <h1 className="text-base font-bold text-white">
                {profile?.karigar.name ?? "Karigar"}
              </h1>
              <p className="text-xs text-velvet-200">
                {profile?.karigar.village ?? "Workshop Account"}
              </p>
            </div>
          </div>

          {/* Language Switcher */}
          <div className="flex items-center gap-1.5" role="group" aria-label="Choose language">
            {(["KN", "HI", "TE"] as const).map((code) => {
              const active = language === code;
              return (
                <button
                  key={code}
                  type="button"
                  lang={code.toLowerCase()}
                  onClick={() => switchLang(code)}
                  className={`min-h-9 rounded-lg border px-2.5 text-xs font-semibold transition-colors cursor-pointer ${
                    active
                      ? "border-gold-400 bg-gold-400 text-velvet-950"
                      : "border-velvet-700 bg-velvet-950 text-velvet-200 hover:border-gold-400"
                  }`}
                >
                  {LANGUAGE_NAMES[code]}
                </button>
              );
            })}
          </div>
        </div>
      </header>

      <main className="mx-auto max-w-2xl space-y-5 px-4 py-5">
        {/* Dues Strip */}
        <div className="grid grid-cols-2 gap-3">
          <div className="rounded-xl border border-velvet-700 bg-velvet-900 p-3.5">
            <p className="text-xs text-velvet-200" lang={language.toLowerCase()}>
              {t("duesPending")}
            </p>
            <p className="mt-0.5 text-xl font-bold tabular-nums text-gold-400">
              {formatInr(dues.pending)}
            </p>
          </div>
          <div className="rounded-xl border border-velvet-700 bg-velvet-900 p-3.5">
            <p className="text-xs text-velvet-200" lang={language.toLowerCase()}>
              {t("paid")}
            </p>
            <p className="mt-0.5 text-xl font-bold tabular-nums text-verdigris-300">
              {formatInr(dues.paid)}
            </p>
          </div>
        </div>

        {errorMsg && <Notice tone="error">{errorMsg}</Notice>}

        {tab === "jobs" && (
          <div className="space-y-5">
            {jobsLoading && jobs.length === 0 && (
              <div className="h-64 animate-pulse rounded-2xl border border-velvet-700 bg-velvet-900" />
            )}

            {!jobsLoading && jobs.length === 0 && (
              <Notice tone="info">No gold issued to you yet. New jobs appear here.</Notice>
            )}

            {/* 1. Needs Karigar Sign-Off */}
            {pendingSign.map((job) => (
              <AudioContract
                key={job.id}
                job={job}
                language={language}
                mode="sign"
                onConfirm={(method, transcript) => handleConfirm(job.id, method, transcript)}
              />
            ))}

            {/* 2. Awaiting Both Approvals */}
            {awaitingApproval.map((job) => {
              const issuedMg = (parseGrams(job.issued_weight_g) ?? 0) as Milligrams;
              const ghatMg = (parseGrams(job.agreed_ghat_g) ?? 0) as Milligrams;
              const ornamentMg = (parseGrams(job.returned_ornament_g ?? "0") ?? 0) as Milligrams;
              const scrapMg = (parseGrams(job.returned_scrap_g ?? "0") ?? 0) as Milligrams;
              const varianceMg = (parseGrams(
                (job.variance_g ?? "0").replace(/^\+/, "").replace(/^-/, ""),
              ) ?? 0) as Milligrams;
              const signedVar = (job.variance_g?.startsWith("-") ? -varianceMg : varianceMg) as Milligrams;
              const wagePaise = (parseRupees(job.piece_rate_wage) ?? 0) as Paise;

              return (
                <article
                  key={job.id}
                  className="rounded-2xl border border-velvet-700 bg-velvet-900 p-5 space-y-4"
                >
                  <h2 className="text-lg font-bold text-white">{job.ornament_type}</h2>
                  <ReconciliationCard
                    mode="result"
                    issuedMg={issuedMg}
                    ornamentMg={ornamentMg}
                    scrapMg={scrapMg}
                    ghatMg={ghatMg}
                    varianceMg={signedVar}
                    outcome="BALANCED"
                    wageFormatted={formatInr(wagePaise)}
                    karigarName={profile?.karigar.name ?? "Karigar"}
                    jewellerApproved={Boolean(job.jeweller_approved_at)}
                    karigarApproved={Boolean(job.karigar_approved_at)}
                    receiptHash={job.settlement_hash}
                    scalePhotoUrl={job.scale_photo_path}
                  />
                  {!job.karigar_approved_at && (
                    <Button
                      size="xl"
                      variant="confirm"
                      loading={busyId === job.id}
                      onClick={() => void handleApproveSettlement(job.id)}
                      icon={<CheckCircle2 className="h-6 w-6" />}
                      className="w-full"
                    >
                      <span lang={language.toLowerCase()}>{t("approveSettlement")}</span>
                    </Button>
                  )}
                </article>
              );
            })}

            {/* 3. In Progress */}
            {inProgress.map((job) => {
              const issuedMg = (parseGrams(job.issued_weight_g) ?? 0) as Milligrams;
              return (
                <article
                  key={job.id}
                  className="rounded-2xl border border-velvet-700 bg-velvet-900 p-5 space-y-3"
                >
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div>
                      <h3 className="text-lg font-bold text-white">{job.ornament_type}</h3>
                      <p className="text-xs text-velvet-200">
                        {job.purity_karat} · Ghat {job.agreed_ghat_pct}% ({job.agreed_ghat_g} g)
                      </p>
                    </div>
                    <ScaleReadout label={t("goldIssued")} valueMg={issuedMg} size="sm" />
                  </div>
                  <MilestoneStepper
                    current={job.milestone}
                    dark
                    interactive
                    disabled={busyId === job.id}
                    onAdvance={(next) => void handleAdvanceMilestone(job.id, next)}
                  />
                </article>
              );
            })}

            {/* 4. Completed / Disputed */}
            {completedOrDisputed.map((job) => {
              const wagePaise = (parseRupees(job.piece_rate_wage) ?? 0) as Paise;
              return (
                <div
                  key={job.id}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-velvet-700 bg-velvet-900 px-4 py-3 text-sm"
                >
                  <div>
                    <p className="font-semibold text-white">{job.ornament_type}</p>
                    <p className="text-xs text-velvet-200">
                      {job.issued_weight_g} g · {job.status}
                    </p>
                  </div>
                  <span className="font-semibold tabular-nums text-verdigris-300">
                    {formatInr(wagePaise)}
                  </span>
                </div>
              );
            })}
          </div>
        )}

        {tab === "passport" && profile && (
          <KariKoshCard kosh={profile.kari_kosh} language={language} />
        )}
      </main>

      {/* Bottom Tab Navigation (>= 56px tall) */}
      <nav
        aria-label="Karigar navigation"
        className="fixed inset-x-0 bottom-0 border-t border-velvet-700 bg-velvet-900"
      >
        <div className="mx-auto grid max-w-2xl grid-cols-2">
          <button
            type="button"
            onClick={() => setTab("jobs")}
            className={`flex min-h-14 items-center justify-center gap-2 text-sm font-semibold cursor-pointer ${
              tab === "jobs" ? "bg-velvet-950 text-gold-400" : "text-velvet-200"
            }`}
          >
            <Briefcase className="h-5 w-5" aria-hidden="true" />
            <span lang={language.toLowerCase()}>{t("yourJobs")}</span>
          </button>
          <button
            type="button"
            onClick={() => setTab("passport")}
            className={`flex min-h-14 items-center justify-center gap-2 text-sm font-semibold cursor-pointer ${
              tab === "passport" ? "bg-velvet-950 text-gold-400" : "text-velvet-200"
            }`}
          >
            <ShieldCheck className="h-5 w-5" aria-hidden="true" />
            <span lang={language.toLowerCase()}>{t("passport")}</span>
          </button>
        </div>
      </nav>
    </div>
  );
}
