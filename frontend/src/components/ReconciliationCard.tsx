"use client";

import { AlertTriangle, Check, CheckCircle2, Copy } from "lucide-react";
import { useState } from "react";
import { ScaleReadout } from "@/components/ui/ScaleReadout";
import { shortHash } from "@/lib/format";
import { classifyVariance, formatGrams, type Milligrams } from "@/lib/mg";

interface PreviewProps {
  mode: "preview";
  issuedMg: Milligrams;
  ornamentMg: Milligrams;
  scrapMg: Milligrams;
  ghatMg: Milligrams;
  varianceMg: Milligrams;
}

interface ResultProps {
  mode: "result";
  issuedMg: Milligrams;
  ornamentMg: Milligrams;
  scrapMg: Milligrams;
  ghatMg: Milligrams;
  varianceMg: Milligrams;
  outcome: "BALANCED" | "DISPUTE_FLAGGED";
  wageFormatted: string;
  karigarName: string;
  jewellerApproved: boolean;
  karigarApproved: boolean;
  receiptHash: string | null;
  scalePhotoUrl: string | null;
}

type ReconciliationCardProps = PreviewProps | ResultProps;

function ReconciliationRow({
  label,
  value,
  emphasis = false,
}: {
  label: string;
  value: string;
  emphasis?: boolean;
}) {
  return (
    <div
      className={`flex items-center justify-between py-1 text-sm ${
        emphasis ? "border-t border-muslin-200 pt-2 font-bold text-ink-900" : "text-ink-600"
      }`}
    >
      <span>{label}</span>
      <span className="tabular-nums font-medium text-ink-900">{value}</span>
    </div>
  );
}

export function ReconciliationCard(props: ReconciliationCardProps) {
  const [copied, setCopied] = useState(false);

  const copyHash = (hash: string) => {
    void navigator.clipboard?.writeText(hash);
    setCopied(true);
    setTimeout(() => setCopied(false), 1800);
  };

  if (props.mode === "preview") {
    const cls = classifyVariance(props.varianceMg);
    const badgeStyle =
      cls === "WITHIN_TOLERANCE"
        ? "bg-verdigris-100 text-verdigris-700"
        : "bg-madder-100 text-madder-700";

    return (
      <div className="rounded-xl border border-muslin-200 bg-muslin-50 p-4 space-y-2">
        <div className="flex items-center justify-between gap-2">
          <p className="text-xs font-semibold text-ink-600">
            Preview · The server confirms the final result
          </p>
          <span className={`rounded-full px-2.5 py-0.5 text-xs font-semibold ${badgeStyle}`}>
            {cls === "WITHIN_TOLERANCE" ? "Within ±5 mg tolerance" : `${Math.abs(props.varianceMg)} mg off`}
          </span>
        </div>

        <ReconciliationRow label="Issued" value={`${formatGrams(props.issuedMg)} g`} />
        <ReconciliationRow label="Ornament" value={`-${formatGrams(props.ornamentMg)} g`} />
        <ReconciliationRow label="Scrap (hawa)" value={`-${formatGrams(props.scrapMg)} g`} />
        <ReconciliationRow label="Agreed ghat" value={`-${formatGrams(props.ghatMg)} g`} />
        <ReconciliationRow
          label="Unaccounted"
          value={`${formatGrams(props.varianceMg, { signed: true })} g`}
          emphasis
        />
      </div>
    );
  }

  const isBalanced = props.outcome === "BALANCED";
  const bothApproved = props.jewellerApproved && props.karigarApproved;

  return (
    <div
      className={`rounded-xl border p-4 space-y-3 ${
        isBalanced
          ? "border-verdigris-700/25 bg-verdigris-100/50"
          : "border-madder-700/25 bg-madder-100/50"
      }`}
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          {isBalanced ? (
            <CheckCircle2 className="h-5 w-5 text-verdigris-700 shrink-0" aria-hidden="true" />
          ) : (
            <AlertTriangle className="h-5 w-5 text-madder-700 shrink-0" aria-hidden="true" />
          )}
          <p className={`text-sm font-bold ${isBalanced ? "text-verdigris-700" : "text-madder-700"}`}>
            {isBalanced
              ? bothApproved
                ? `Balanced. Wage ${props.wageFormatted} cleared.`
                : `Balanced. Waiting for ${props.karigarApproved ? "jeweller" : props.karigarName} to approve.`
              : `${Math.abs(props.varianceMg)} mg unaccounted for. Both of you can see this record.`}
          </p>
        </div>

        <ScaleReadout
          label="Variance"
          valueMg={props.varianceMg}
          tone={isBalanced ? "ok" : "alert"}
          size="sm"
          signed
        />
      </div>

      <div className="rounded-lg border border-muslin-200 bg-white px-3.5 py-2.5">
        <ReconciliationRow label="Issued" value={`${formatGrams(props.issuedMg)} g`} />
        <ReconciliationRow label="Ornament" value={`-${formatGrams(props.ornamentMg)} g`} />
        <ReconciliationRow label="Scrap (hawa)" value={`-${formatGrams(props.scrapMg)} g`} />
        <ReconciliationRow label="Agreed ghat" value={`-${formatGrams(props.ghatMg)} g`} />
        <ReconciliationRow
          label="Variance"
          value={`${formatGrams(props.varianceMg, { signed: true })} g`}
          emphasis
        />
      </div>

      {!isBalanced && (
        <div className="flex flex-wrap items-center gap-3 text-xs text-madder-700">
          {props.scalePhotoUrl && (
            // eslint-disable-next-line @next/next/no-img-element
            <img
              src={props.scalePhotoUrl}
              alt="Original issued gold scale photo"
              className="h-16 w-24 rounded-lg border border-madder-300 object-cover"
            />
          )}
          <p className="font-medium">Next step: weigh again together using the original scale photo.</p>
        </div>
      )}

      {props.receiptHash && (
        <div className="flex items-center justify-between gap-2 rounded-lg border border-muslin-200 bg-white px-3 py-2 text-xs text-ink-600">
          <span className="font-mono">Receipt: {shortHash(props.receiptHash)}</span>
          <button
            type="button"
            onClick={() => {
              if (props.receiptHash) copyHash(props.receiptHash);
            }}
            className="inline-flex items-center gap-1 font-semibold text-ink-900 hover:underline cursor-pointer"
          >
            {copied ? <Check className="h-3.5 w-3.5 text-verdigris-700" /> : <Copy className="h-3.5 w-3.5" />}
            <span>{copied ? "Copied" : "Copy hash"}</span>
          </button>
        </div>
      )}
    </div>
  );
}
