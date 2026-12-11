"use client";

import { CheckCircle2, Send } from "lucide-react";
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
  { value: "CASTING", label: "Die-Casting (1.5%–3.5%)" },
  { value: "PLAIN_HANDCRAFTED", label: "Plain Handcrafted (2.5%–4.5%)" },
  { value: "FILIGREE", label: "Filigree / Nakashi (5.5%–8.5%)" },
  { value: "STONE_SETTING", label: "Stone Setting (6.0%–9.5%)" },
];

export function IssueJobForm({
  karigars,
  onIssued,
}: {
  karigars: KarigarSummary[];
  onIssued: (job: Job) => void;
}) {
  const [karigarId, setKarigarId] = useState<number>(karigars[0]?.id ?? 1);
  const [weightText, setWeightText] = useState("54.250");
  const [verified, setVerified] = useState(false);
  const [purity, setPurity] = useState("22K");
  const [ornament, setOrnament] = useState("Temple Bangles");
  const [craftType, setCraftType] = useState<CraftType>("CASTING");
  const [wastagePct, setWastagePct] = useState("3.50");
  const [wageText, setWageText] = useState("4500.00");
  const [dueDate, setDueDate] = useState(() => {
    const d = new Date(Date.now() + 4 * 86400 * 1000);
    return d.toISOString().slice(0, 10);
  });
  const [notes, setNotes] = useState("");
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
  const previewGhat =
    parsedWeightMg !== null ? previewGhatMg(parsedWeightMg, wastagePct) : null;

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
        due_date: dueDate ? `${dueDate}T18:00:00Z` : null,
        scale_photo_path: null,
        notes: notes.trim(),
      });
      setIssuedJob(created);
      onIssued(created);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not issue gold job. Try again.");
    } finally {
      setSubmitting(false);
    }
  };

  if (issuedJob) {
    return (
      <section className="rounded-2xl border border-verdigris-700/25 bg-white p-6 space-y-4 shadow-xs">
        <div className="flex items-start gap-3">
          <CheckCircle2 className="mt-0.5 h-6 w-6 text-verdigris-700 shrink-0" aria-hidden="true" />
          <div>
            <h2 className="text-lg font-bold text-ink-900">
              Issued {issuedJob.issued_weight_g} g to {issuedJob.karigar_name ?? `Karigar #${issuedJob.karigar_id}`}
            </h2>
            <p className="text-sm text-ink-600">
              Waiting for karigar voice or tap confirmation. Issue hash:{" "}
              <code className="font-mono text-ink-900">{shortHash(issuedJob.issue_hash)}</code>
            </p>
          </div>
        </div>

        <div className="flex flex-wrap gap-3">
          <ScaleReadout
            label="Issued Gold"
            valueMg={(parseGrams(issuedJob.issued_weight_g) ?? 0) as Milligrams}
            size="md"
          />
          <ScaleReadout
            label="Agreed Ghat"
            valueMg={(parseGrams(issuedJob.agreed_ghat_g) ?? 0) as Milligrams}
            size="md"
          />
        </div>

        {issuedJob.voice_script && (
          <div className="rounded-xl border border-velvet-700 bg-velvet-950 p-4 text-sm text-velvet-200">
            <p className="text-xs font-semibold text-gold-400">Vernacular Contract Dispatched</p>
            <p className="mt-1 leading-relaxed text-white">{issuedJob.voice_script}</p>
          </div>
        )}

        <Button
          variant="primary"
          onClick={() => {
            setIssuedJob(null);
            setVerified(false);
            setOutlierAck(false);
          }}
        >
          Issue another order
        </Button>
      </section>
    );
  }

  return (
    <form
      onSubmit={handleSubmit}
      className="rounded-2xl border border-muslin-200 bg-white p-6 space-y-5 shadow-xs"
    >
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-muslin-200 pb-4">
        <div>
          <h2 className="text-lg font-bold text-ink-900">Issue Raw Gold</h2>
          <p className="text-xs text-ink-600">
            Scan scale, verify fair wastage, and dispatch vernacular audio contract.
          </p>
        </div>
        {parsedWeightMg !== null && (
          <ScaleReadout label="Weight to Issue" valueMg={parsedWeightMg} size="sm" />
        )}
      </div>

      <Field id="karigar-select" label="Karigar (Goldsmith)">
        <select
          id="karigar-select"
          value={karigarId}
          onChange={(e) => setKarigarId(Number(e.target.value))}
          className="min-h-11 rounded-lg border border-muslin-200 bg-muslin-50 px-3 text-sm font-medium text-ink-900"
        >
          {karigars.map((k) => (
            <option key={k.id} value={k.id}>
              {k.name} · {k.preferred_language} (KariKosh {k.kari_kosh_score})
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

      <div className="grid gap-4 sm:grid-cols-2">
        <Field
          id="issued-weight"
          label="Issued Weight (g)"
          hint="3 decimal places (milligrams)"
          error={weightText && parsedWeightMg === null ? "Enter a valid weight like 54.250" : null}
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
            className="min-h-11 rounded-lg border border-muslin-200 bg-muslin-50 px-3 text-sm font-semibold tabular-nums text-ink-900"
          />
        </Field>

        <Field id="purity-select" label="Gold Purity">
          <select
            id="purity-select"
            value={purity}
            onChange={(e) => setPurity(e.target.value)}
            className="min-h-11 rounded-lg border border-muslin-200 bg-muslin-50 px-3 text-sm font-medium text-ink-900"
          >
            <option value="24K">24K (999)</option>
            <option value="22K">22K (916)</option>
            <option value="18K">18K (750)</option>
            <option value="14K">14K (585)</option>
          </select>
        </Field>
      </div>

      <div className="grid gap-4 sm:grid-cols-2">
        <Field id="ornament-input" label="Ornament Name">
          <input
            id="ornament-input"
            type="text"
            value={ornament}
            onChange={(e) => setOrnament(e.target.value)}
            placeholder="e.g. Temple Bangles"
            className="min-h-11 rounded-lg border border-muslin-200 bg-muslin-50 px-3 text-sm text-ink-900"
          />
        </Field>

        <Field id="craft-select" label="Craft Category">
          <select
            id="craft-select"
            value={craftType}
            onChange={(e) => {
              setCraftType(e.target.value as CraftType);
              setOutlierAck(false);
            }}
            className="min-h-11 rounded-lg border border-muslin-200 bg-muslin-50 px-3 text-sm text-ink-900"
          >
            {CRAFT_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>
        </Field>
      </div>

      <div className="space-y-2.5">
        <div className="grid gap-4 sm:grid-cols-3">
          <Field
            id="wastage-pct"
            label="Agreed Ghat (%)"
            hint={previewGhat !== null ? `Allowed loss: ${(previewGhat / 1000).toFixed(3)} g` : undefined}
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
              className="min-h-11 rounded-lg border border-muslin-200 bg-muslin-50 px-3 text-sm font-semibold tabular-nums text-ink-900"
            />
          </Field>

          <Field
            id="piece-wage"
            label="Piece-Rate Wage (₹)"
            error={wageText && parsedWagePaise === null ? "Enter valid INR amount" : null}
          >
            <input
              id="piece-wage"
              type="text"
              inputMode="decimal"
              value={wageText}
              onChange={(e) => setWageText(e.target.value)}
              className="min-h-11 rounded-lg border border-muslin-200 bg-muslin-50 px-3 text-sm font-semibold tabular-nums text-ink-900"
            />
          </Field>

          <Field id="due-date" label="Wedding / Due Date">
            <input
              id="due-date"
              type="date"
              value={dueDate}
              onChange={(e) => setDueDate(e.target.value)}
              className="min-h-11 rounded-lg border border-muslin-200 bg-muslin-50 px-3 text-sm text-ink-900"
            />
          </Field>
        </div>

        <WastageBadge check={policyCheck} loading={policyLoading} />

        {isRedOutlier && (
          <label className="flex min-h-11 cursor-pointer items-center gap-2.5 rounded-lg border border-madder-300 bg-madder-100/60 px-3 py-2 text-xs font-semibold text-madder-700">
            <input
              type="checkbox"
              checked={outlierAck}
              onChange={(e) => setOutlierAck(e.target.checked)}
              className="h-4 w-4 accent-madder-700"
            />
            <span>I understand this ghat percentage is outside the usual range</span>
          </label>
        )}
      </div>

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
