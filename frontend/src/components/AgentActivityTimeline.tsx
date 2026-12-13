"use client";

import { ChevronDown, ChevronUp, Terminal } from "lucide-react";
import { useState } from "react";
import { formatDateTime } from "@/lib/format";
import type { AgentToolStep } from "@/lib/types";

export function AgentActivityTimeline({
  steps,
  dark = false,
}: {
  steps: AgentToolStep[];
  dark?: boolean;
}) {
  const [open, setOpen] = useState(false);

  if (steps.length === 0) return null;

  return (
    <div
      className={`rounded-md border text-xs ${
        dark
          ? "border-velvet-700 bg-velvet-950 text-velvet-200"
          : "border-muslin-200 bg-muslin-50 text-ink-600"
      }`}
    >
      <button
        type="button"
        onClick={() => setOpen((prev) => !prev)}
        className="flex min-h-9 w-full items-center justify-between px-3 py-2 text-left font-semibold cursor-pointer"
      >
        <span className="inline-flex items-center gap-1.5">
          <Terminal className="h-3.5 w-3.5" aria-hidden="true" />
          <span>Executed tool trace ({steps.length} steps)</span>
        </span>
        {open ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
      </button>

      {open && (
        <ol
          className={`divide-y border-t px-3 py-1 ${
            dark ? "divide-velvet-700 border-velvet-700" : "divide-muslin-200 border-muslin-200"
          }`}
        >
          {steps.map((s) => (
            <li key={s.step} className="py-2 space-y-0.5">
              <div className="flex items-center justify-between gap-2">
                <span className={`font-mono font-semibold ${dark ? "text-gold-400" : "text-ink-900"}`}>
                  {s.step}. {s.tool_name}
                </span>
                <span className="text-[11px] opacity-75">{formatDateTime(s.recorded_at)}</span>
              </div>
              <p className={dark ? "text-velvet-200" : "text-ink-600"}>{s.observation}</p>
            </li>
          ))}
        </ol>
      )}
    </div>
  );
}
