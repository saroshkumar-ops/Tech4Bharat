"use client";

import { AlertTriangle, CheckCircle2, OctagonAlert } from "lucide-react";
import type { PolicyCheck, WastageStatus } from "@/lib/types";

const DEFAULT_LABELS: Record<WastageStatus, string> = {
  GREEN: "Within the usual range",
  AMBER: "Near the edge of the usual range",
  RED: "Outside the usual range",
};

const STYLE: Record<WastageStatus, { box: string; Icon: typeof CheckCircle2 }> = {
  GREEN: {
    box: "bg-verdigris-100 border-verdigris-700/25 text-verdigris-700",
    Icon: CheckCircle2,
  },
  AMBER: {
    box: "bg-saffron-100 border-saffron-700/25 text-saffron-700",
    Icon: AlertTriangle,
  },
  RED: {
    box: "bg-madder-100 border-madder-700/30 text-madder-700",
    Icon: OctagonAlert,
  },
};

export function WastageBadge({
  check,
  loading = false,
  labels = DEFAULT_LABELS,
}: {
  check: PolicyCheck | undefined;
  loading?: boolean;
  labels?: Record<WastageStatus, string>;
}) {
  if (!check && !loading) return null;

  if (!check && loading) {
    return (
      <div
        aria-live="polite"
        className="rounded-xl border border-muslin-200 bg-muslin-50 px-3.5 py-2.5 text-xs text-ink-600"
      >
        Checking craft wastage band…
      </div>
    );
  }

  if (!check) return null;

  const { box, Icon } = STYLE[check.status];
  return (
    <div
      aria-live="polite"
      className={`rounded-xl border px-3.5 py-2.5 text-xs transition-opacity ${box} ${
        loading ? "opacity-60" : "opacity-100"
      }`}
    >
      <div className="flex items-center gap-2 font-semibold">
        <Icon className="h-4 w-4 shrink-0" aria-hidden="true" />
        <span>{labels[check.status]}</span>
        <span className="ml-auto tabular-nums">
          Band {check.band_min_pct}–{check.band_max_pct}%
        </span>
      </div>
      <p className="mt-1 opacity-90">
        {check.message} Allowed ghat: <strong className="tabular-nums">{check.agreed_ghat_g} g</strong>
      </p>
    </div>
  );
}
