"use client";

import { CheckCircle2, Send } from "lucide-react";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { ScaleScanner } from "@/components/ScaleScanner";
import { WastageBadge } from "@/components/WastageBadge";
import { Button } from "@/components/ui/Button";
import { Field } from "@/components/ui/Field";
import { Notice } from "@/components/ui/Notice";
import { ScaleReadout } from "@/components/ui/ScaleReadout";
import { api, ApiError } from "@/lib/api";
import { shortHash } from "@/lib/format";
import { useWastageCheck } from "@/lib/hooks";
import { parseGrams, previewGhatMg, type Milligrams } from "@/lib/mg";
import { parseRupees } from "@/lib/money";
import type { CraftType, Job, KarigarSummary, OcrResult } from "@/lib/types";

const CRAFT_OPTIONS: Array<{ value: CraftType; label: string }> = [
  { value: "PLAIN_HANDCRAFTED", label: "Plain Handcrafted (3.0%–4.0%)" },
  { value: "CASTING", label: "Die-Casting (1.5%–2.5%)" },
  { value: "FILIGREE", label: "Filigree / Nakashi (6.0%–9.0%)" },
  { value: "STONE_SETTING", label: "Stone Setting (6.0%–9.0%)" },
];

export function IssueJobForm({
  karigars,
  onIssued,
}: {
  karigars: KarigarSummary[];
  onIssued: (job: Job) => void;
}) {
  const router = useRouter();
  const [karigarId, setKarigarId] = useState<number>(karigars[0]?.id ?? 1);
  const [weightText, setWeightText] = useState("54.250");
  const [verified, setVerified] = useState(false);
  const [purity, setPurity] = useState("22K");
  const [ornament, setOrnament] = useState("Temple Bangles");
  const [craftType, setCraftType] = useState<CraftType>("PLAIN_HANDCRAFTED");
  const [wastagePct, setWastagePct] = useState("3.50");
  const [wageText, setWageText] = useState("4500.00");
  const [dueDate, setDueDate] = useState(() => {
    const d = new Date(Date.now() + 4 * 86400 * 1000);
    return d.toISOString().slice(0, 10);
  });
  const [notes, setNotes] = useState("");
  const [scaleDigest, setScaleDigest] = useState<string | null>(null);
  const [outlierAck, setOutlierAck] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [issuedJob, setIssuedJob] = useState<Job | null>(null);

  const { data: policyCheck, isLoading: policyLoading } = useWastageCheck(
    craftType,
    wastagePct,
    weightText,
  );

  const parsedWeightMg = parseGrams(weightText);
  const parsedWagePaise = parseRupees(wageText);
  const previewGhat = parsedWeightMg !== null ? previewGhatMg(parsedWeightMg, wastagePct) : null;

  const isRedOutlier = policyCheck?.status === "RED";
  const canSubmit =
    Boolean(karigarId) &&
    parsedWeightMg !== null &&
    verified &&
    parsedWagePaise !== null &&
    Boolean(ornament.trim()) &&
    (!isRedOutlier || outlierAck) &&
    !submitting;

  const handleOcr = (ocr: OcrResult) => {
    setWeightText(ocr.weight_grams);
    if (ocr.purity_karat) setPurity(ocr.purity_karat);
    if (ocr.ornament_type) setOrnament(ocr.ornament_type);
    if (ocr.notes) setNotes(ocr.notes);
    if (ocr.suggested_craft_type) setCraftType(ocr.suggested_craft_type);
    setScaleDigest(ocr.scale_evidence_digest ?? null);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!canSubmit) return;

    setSubmitting(true);
    setError(null);
    try {
      const created = await api.issueJob({
        jeweller_id: 1,
        karigar_id: karigarId,
        ornament_type: ornament.trim(),
        craft_type: craftType,
        purity_karat: purity,
        issued_weight_g: weightText.trim(),
        agreed_ghat_pct: wastagePct.trim(),
        piece_rate_wage: wageText.trim(),
        due_date: dueDate ? `${dueDate}T18:00:00Z` : new Date(Date.now() + 4 * 86400 * 1000).toISOString(),
        scale_photo_path: null,
        scale_evidence_digest: scaleDigest,
        notes: notes.trim(),
        wastage_acknowledged: outlierAck,
      });
      setIssuedJob(created);
      onIssued(created);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not issue gold job.");
    } finally {
      setSubmitting(false);
    }
  };

  if (issuedJob) {
    return (
      <section className="rounded-lg border border-verdigris-700/30 bg-white p-5 space-y-4">
        <div className="flex items-start gap-2.5">
          <CheckCircle2 className="mt-0.5 h-5 w-5 text-verdigris-700 shrink-0" aria-hidden="true" />
          <div>
            <h2 className="text-base font-bold text-ink-900">
              Issued {issuedJob.issued_weight_g} g to{" "}
              {issuedJob.karigar_name ?? `Karigar #${issuedJob.karigar_id}`}
            </h2>
            <p className="text-xs text-ink-600">
              Hash <code className="font-mono text-ink-900">{shortHash(issuedJob.issue_hash)}</code>
              {" · "}Waiting for karigar sign-off
            </p>
          </div>
        </div>

        <div className="flex flex-wrap gap-3">
          <ScaleReadout
            label="Issued"
            valueMg={(parseGrams(issuedJob.issued_weight_g) ?? 0) as Milligrams}
            size="sm"
          />
          <ScaleReadout
            label="Allowed Ghat"
            valueMg={(parseGrams(issuedJob.agreed_ghat_g) ?? 0) as Milligrams}
            size="sm"
          />
        </div>

        {issuedJob.voice_script && (
          <div className="rounded-lg bg-velvet-950 p-3.5 text-sm text-white">
            <p className="text-xs font-medium text-gold-400">Vernacular Audio Dispatched</p>
            <p className="mt-1 leading-relaxed">{issuedJob.voice_script}</p>
          </div>
        )}

        <div className="flex flex-wrap gap-2">
          <Button
            variant="primary"
            onClick={() => {
              if (typeof window !== "undefined") {
                window.localStorage.setItem("swarnasetu_karigar_id", String(issuedJob.karigar_id));
              }
              router.push("/karigar");
            }}
          >
            Open {issuedJob.karigar_name ?? `Karigar #${issuedJob.karigar_id}`}&apos;s View →
          </Button>
          <Button
            variant="secondary"
            onClick={() => {
              setIssuedJob(null);
              setVerified(false);
              setOutlierAck(false);
            }}
          >
            Issue another order
          </Button>
        </div>
      </section>
    );
  }

  return (
    <form
      onSubmit={handleSubmit}
      className="rounded-lg border border-muslin-200 bg-white p-5 space-y-4"
    >
      <div className="flex items-center justify-between gap-3 border-b border-muslin-200 pb-3">
        <h2 className="text-base font-bold text-ink-900">New Gold Issue</h2>
        {parsedWeightMg !== null && (
          <ScaleReadout label="Scale" valueMg={parsedWeightMg} size="sm" />
        )}
      </div>

      <Field id="karigar-select" label="Karigar">
        <select
          id="karigar-select"
          value={karigarId}
          onChange={(e) => setKarigarId(Number(e.target.value))}
          className="min-h-10 rounded-md border border-muslin-200 bg-muslin-50 px-3 text-sm font-medium text-ink-900"
        >
          {karigars.map((k) => (
            <option key={k.id} value={k.id}>
              {k.name} · {k.preferred_language} (Score {k.kari_kosh_score})
            </option>
          ))}
        </select>
      </Field>

      <ScaleScanner
        verified={verified}
        onVerifiedChange={setVerified}
        onResult={handleOcr}
        onClear={() => setWeightText("")}
      />

      <div className="grid gap-3 sm:grid-cols-2">
        <Field
          id="issued-weight"
          label="Issued Weight (g)"
          error={weightText && parsedWeightMg === null ? "Use 0.001g format" : null}
        >
          <input
            id="issued-weight"
            type="text"
            inputMode="decimal"
            value={weightText}
            onChange={(e) => {
              setWeightText(e.target.value);
              setVerified(false);
            }}
            className="min-h-10 rounded-md border border-muslin-200 bg-muslin-50 px-3 text-sm font-semibold tabular-nums text-ink-900"
          />
        </Field>

        <Field id="purity-select" label="Purity">
          <select
            id="purity-select"
            value={purity}
            onChange={(e) => setPurity(e.target.value)}
            className="min-h-10 rounded-md border border-muslin-200 bg-muslin-50 px-3 text-sm font-medium text-ink-900"
          >
            <option value="24K">24K</option>
            <option value="22K">22K</option>
            <option value="18K">18K</option>
            <option value="14K">14K</option>
          </select>
        </Field>
      </div>

      <div className="grid gap-3 sm:grid-cols-2">
        <Field id="ornament-input" label="Ornament">
          <input
            id="ornament-input"
            type="text"
            value={ornament}
            onChange={(e) => setOrnament(e.target.value)}
            className="min-h-10 rounded-md border border-muslin-200 bg-muslin-50 px-3 text-sm text-ink-900"
          />
        </Field>

        <Field id="craft-select" label="Craft Type">
          <select
            id="craft-select"
            value={craftType}
            onChange={(e) => {
              setCraftType(e.target.value as CraftType);
              setOutlierAck(false);
            }}
            className="min-h-10 rounded-md border border-muslin-200 bg-muslin-50 px-3 text-sm text-ink-900"
          >
            {CRAFT_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>
        </Field>
      </div>

      <div className="grid gap-3 sm:grid-cols-3">
        <Field
          id="wastage-pct"
          label="Ghat (%)"
          hint={previewGhat !== null ? `= ${(previewGhat / 1000).toFixed(3)} g` : undefined}
        >
          <input
            id="wastage-pct"
            type="text"
            inputMode="decimal"
            value={wastagePct}
            onChange={(e) => {
              setWastagePct(e.target.value);
              setOutlierAck(false);
            }}
            className="min-h-10 rounded-md border border-muslin-200 bg-muslin-50 px-3 text-sm font-semibold tabular-nums text-ink-900"
          />
        </Field>

        <Field
          id="piece-wage"
          label="Wage (₹)"
          error={wageText && parsedWagePaise === null ? "Invalid INR" : null}
        >
          <input
            id="piece-wage"
            type="text"
            inputMode="decimal"
            value={wageText}
            onChange={(e) => setWageText(e.target.value)}
            className="min-h-10 rounded-md border border-muslin-200 bg-muslin-50 px-3 text-sm font-semibold tabular-nums text-ink-900"
          />
        </Field>

        <Field id="due-date" label="Due Date">
          <input
            id="due-date"
            type="date"
            value={dueDate}
            onChange={(e) => setDueDate(e.target.value)}
            className="min-h-10 rounded-md border border-muslin-200 bg-muslin-50 px-3 text-sm text-ink-900"
          />
        </Field>
      </div>

      <WastageBadge check={policyCheck} loading={policyLoading} />

      {isRedOutlier && (
        <label className="flex cursor-pointer items-center gap-2 rounded-md border border-madder-300 bg-madder-100/60 px-3 py-2 text-xs font-semibold text-madder-700">
          <input
            type="checkbox"
            checked={outlierAck}
            onChange={(e) => setOutlierAck(e.target.checked)}
            className="h-4 w-4 accent-madder-700"
          />
          <span>I understand this ghat percentage is outside the usual range</span>
        </label>
      )}

      {error && <Notice tone="error">{error}</Notice>}

      <Button
        type="submit"
        variant="primary"
        loading={submitting}
        disabled={!canSubmit}
        icon={<Send className="h-4 w-4" />}
        className="w-full"
      >
        Issue Gold &amp; Send Voice Contract
      </Button>
    </form>
  );
}
