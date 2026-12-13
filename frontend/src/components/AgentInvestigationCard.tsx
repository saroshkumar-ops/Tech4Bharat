"use client";

import { AlertCircle, CheckCircle2, RefreshCw, Sparkles } from "lucide-react";
import { useState } from "react";
import { AgentActivityTimeline } from "@/components/AgentActivityTimeline";
import { EvidenceRequestCard } from "@/components/EvidenceRequestCard";
import { Button } from "@/components/ui/Button";
import { Notice } from "@/components/ui/Notice";
import { api, ApiError } from "@/lib/api";
import { useAgentRuns } from "@/lib/hooks";
import type { AgentRun, AgentRunStatus } from "@/lib/types";

const STATUS_BADGE: Record<AgentRunStatus, { label: string; style: string }> = {
  COMPLETED: {
    label: "Advisory Ready",
    style: "bg-verdigris-100 text-verdigris-700 border-verdigris-700/20",
  },
  WAITING_FOR_EVIDENCE: {
    label: "Waiting for Evidence",
    style: "bg-saffron-100 text-saffron-700 border-saffron-700/25",
  },
  MANUAL_REVIEW: {
    label: "Joint Manual Review",
    style: "bg-madder-100 text-madder-700 border-madder-700/25",
  },
  FAILED: {
    label: "Unavailable — Manual Review",
    style: "bg-madder-100 text-madder-700 border-madder-700/25",
  },
  STALE: {
    label: "Stale (Return Updated)",
    style: "bg-muslin-50 text-ink-600 border-muslin-200",
  },
};

export function AgentInvestigationCard({
  jobId,
  actorRole,
  dark = false,
  onRunUpdated,
}: {
  jobId: string;
  actorRole: "jeweller" | "karigar";
  dark?: boolean;
  onRunUpdated?: () => void;
}) {
  const { data: runs = [], isLoading, error: loadError, mutate } = useAgentRuns(
    jobId,
    actorRole,
    true,
  );
  const [running, setRunning] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  const latest: AgentRun | undefined = runs[0];

  const startInvestigation = async () => {
    setRunning(true);
    setActionError(null);
    try {
      await api.investigateJob(jobId, actorRole);
      await mutate();
      onRunUpdated?.();
    } catch (err) {
      setActionError(
        err instanceof ApiError
          ? err.message
          : "AI investigation could not run. Use joint re-weighing below.",
      );
    } finally {
      setRunning(false);
    }
  };

  return (
    <section
      className={`rounded-lg border p-4 space-y-3 text-sm ${
        dark
          ? "border-velvet-700 bg-velvet-950 text-white"
          : "border-muslin-200 bg-white text-ink-900"
      }`}
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Sparkles
            className={`h-4 w-4 ${dark ? "text-gold-400" : "text-gold-700"}`}
            aria-hidden="true"
          />
          <h4 className="font-bold">Assurance Agent Investigation</h4>
          {latest && (latest.execution_mode === "mock_simulation" || latest.is_mock_simulation) && (
            <span className="rounded border border-saffron-700/30 bg-saffron-100 px-1.5 py-0.5 text-[10px] font-semibold text-saffron-700">
              Mock Simulation
            </span>
          )}
          {latest &&
            !latest.is_mock_simulation &&
            latest.execution_mode === "deterministic_fallback" && (
              <span className="rounded border border-saffron-700/30 bg-saffron-100 px-1.5 py-0.5 text-[10px] font-semibold text-saffron-700">
                Deterministic Fallback{latest.model_id ? ` · ${latest.model_id}` : ""}
              </span>
            )}
          {latest && !latest.is_mock_simulation && latest.execution_mode === "gemini" && (
            <span className="rounded border border-verdigris-700/25 bg-verdigris-100 px-1.5 py-0.5 text-[10px] font-semibold text-verdigris-700">
              Gemini AI{latest.model_id ? ` · ${latest.model_id}` : ""}
            </span>
          )}
        </div>

        <div className="flex items-center gap-2">
          {latest && (
            <span
              className={`rounded-full border px-2.5 py-0.5 text-[11px] font-semibold ${
                STATUS_BADGE[latest.status].style
              }`}
            >
              {STATUS_BADGE[latest.status].label}
            </span>
          )}
          {(!latest ||
            latest.status === "STALE" ||
            latest.status === "FAILED" ||
            latest.status === "MANUAL_REVIEW") && (
            <Button
              size="md"
              variant={dark ? "secondary" : "primary"}
              loading={running}
              onClick={() => void startInvestigation()}
              icon={<RefreshCw className="h-3.5 w-3.5" />}
            >
              {latest?.status === "STALE"
                ? "Re-run Investigation"
                : latest?.status === "FAILED" || latest?.status === "MANUAL_REVIEW"
                  ? "Retry Investigation"
                  : "Investigate Discrepancy"}
            </Button>
          )}
        </div>
      </div>

      {!latest && !isLoading && !loadError && (
        <p className={`text-xs ${dark ? "text-velvet-200" : "text-ink-600"}`}>
          AI advisory only — checks attached evidence and simulates weight differences without
          changing custody or approvals.
        </p>
      )}

      {actionError && <Notice tone="warning">{actionError}</Notice>}

      {latest && (
        <div className="space-y-3">
          <p className={`text-xs leading-relaxed ${dark ? "text-velvet-200" : "text-ink-900"}`}>
            {latest.summary}
          </p>

          {/* Verified Facts vs Candidate Readings */}
          {latest.facts.length > 0 && (
            <div className="grid gap-2 sm:grid-cols-2">
              {latest.facts.map((fact) => (
                <div
                  key={fact.code}
                  className={`rounded-md border px-3 py-2 text-xs ${
                    dark
                      ? "border-velvet-700 bg-velvet-900"
                      : "border-muslin-200 bg-muslin-50"
                  }`}
                >
                  <div className="flex items-center justify-between gap-1">
                    <span className={dark ? "text-velvet-200" : "text-ink-600"}>
                      {fact.label ?? fact.code}
                    </span>
                    <span
                      className={`inline-flex items-center gap-1 font-semibold ${
                        fact.verified
                          ? dark
                            ? "text-verdigris-300"
                            : "text-verdigris-700"
                          : dark
                            ? "text-gold-400"
                            : "text-saffron-700"
                      }`}
                    >
                      {fact.verified ? (
                        <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
                      ) : (
                        <AlertCircle className="h-3 w-3" aria-hidden="true" />
                      )}
                      {fact.verified ? "Verified fact" : "Candidate"}
                    </span>
                  </div>
                  <p className="mt-0.5 font-semibold tabular-nums">
                    {fact.value} {fact.unit ?? ""}
                  </p>
                </div>
              ))}
            </div>
          )}

          {/* Hypothetical What-If Simulation */}
          {latest.simulated_reconciliation && (
            <div
              className={`rounded-md border px-3.5 py-2.5 text-xs space-y-1 ${
                dark
                  ? "border-verdigris-300/30 bg-verdigris-700/20 text-velvet-200"
                  : "border-verdigris-700/25 bg-verdigris-100/50 text-ink-900"
              }`}
            >
              <p className={`font-bold ${dark ? "text-verdigris-300" : "text-verdigris-700"}`}>
                Simulated What-If Reconciliation (Not Saved)
              </p>
              <p className="tabular-nums">
                Ornament {latest.simulated_reconciliation.ornament_g} g + Scrap{" "}
                {latest.simulated_reconciliation.scrap_g} g + Ghat{" "}
                {latest.simulated_reconciliation.agreed_ghat_g} g → Variance{" "}
                <strong>{latest.simulated_reconciliation.variance_g} g</strong>
              </p>
            </div>
          )}

          {/* Missing Evidence Upload & Continuation */}
          {latest.status === "WAITING_FOR_EVIDENCE" && (
            <EvidenceRequestCard
              jobId={jobId}
              actorRole={actorRole}
              reasonMessage={latest.next_action.message}
              dark={dark}
              onContinued={() => {
                void mutate();
                onRunUpdated?.();
              }}
            />
          )}

          {/* Recommended Next Action */}
          {latest.status !== "WAITING_FOR_EVIDENCE" && (
            <div
              className={`rounded-md border px-3 py-2 text-xs ${
                dark ? "border-velvet-700 bg-velvet-900" : "border-muslin-200 bg-muslin-50"
              }`}
            >
              <span className="font-semibold">Recommended next step (Human approval required): </span>
              <span>{latest.next_action.message}</span>
            </div>
          )}

          <AgentActivityTimeline steps={latest.tool_calls} dark={dark} />
        </div>
      )}
    </section>
  );
}
