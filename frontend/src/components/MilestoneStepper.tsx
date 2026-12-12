"use client";

import { Check } from "lucide-react";
import type { Milestone } from "@/lib/types";

const STAGES: Milestone[] = ["ISSUED", "CASTING", "SETTING", "POLISHING", "READY"];

const STAGE_LABEL: Record<Milestone, string> = {
  ISSUED: "Issued",
  CASTING: "Casting",
  SETTING: "Setting",
  POLISHING: "Polishing",
  READY: "Ready",
};

interface MilestoneStepperProps {
  current: Milestone;
  dark?: boolean;
  interactive?: boolean;
  disabled?: boolean;
  onAdvance?: (next: Milestone) => void;
}

export function MilestoneStepper({
  current,
  dark = false,
  interactive = false,
  disabled = false,
  onAdvance,
}: MilestoneStepperProps) {
  const currentIdx = Math.max(0, STAGES.indexOf(current));

  return (
    <div className="flex items-center gap-1.5 overflow-x-auto py-1" aria-label="Workshop progress">
      {STAGES.map((stage, idx) => {
        const done = idx < currentIdx;
        const active = idx === currentIdx;
        const isNext = interactive && idx === currentIdx + 1 && Boolean(onAdvance);

        const pillClass = done
          ? dark
            ? "bg-verdigris-700/35 text-verdigris-300 border-verdigris-300/30"
            : "bg-verdigris-100 text-verdigris-700 border-verdigris-700/20"
          : active
            ? dark
              ? "bg-gold-400 text-velvet-950 border-gold-400 font-bold"
              : "bg-velvet-950 text-white border-velvet-950 font-semibold"
            : dark
              ? "bg-velvet-950 text-velvet-200/70 border-velvet-700"
              : "bg-muslin-50 text-ink-600 border-muslin-200";

        if (isNext) {
          return (
            <button
              key={stage}
              type="button"
              disabled={disabled}
              onClick={() => onAdvance?.(stage)}
              className={`inline-flex min-h-8 shrink-0 items-center gap-1 rounded-full border px-2.5 text-xs font-semibold transition-colors cursor-pointer ${
                dark
                  ? "border-gold-400/60 bg-velvet-900 text-gold-400 hover:bg-gold-400 hover:text-velvet-950"
                  : "border-ink-900/30 bg-white text-ink-900 hover:bg-muslin-50"
              } disabled:opacity-50`}
            >
              <span>Mark {STAGE_LABEL[stage]}</span>
            </button>
          );
        }

        return (
          <span
            key={stage}
            className={`inline-flex min-h-7 shrink-0 items-center gap-1 rounded-full border px-2.5 text-xs ${pillClass}`}
          >
            {done && <Check className="h-3 w-3" aria-hidden="true" />}
            <span>{STAGE_LABEL[stage]}</span>
          </span>
        );
      })}
    </div>
  );
}
