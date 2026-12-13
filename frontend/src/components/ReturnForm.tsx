"use client";

import { Camera } from "lucide-react";
import { useRef, useState } from "react";
import { ReconciliationCard } from "@/components/ReconciliationCard";
import { Button } from "@/components/ui/Button";
import { Field } from "@/components/ui/Field";
import { Notice } from "@/components/ui/Notice";
import { api, ApiError } from "@/lib/api";
import { diffMg, parseGrams, sumMg, type Milligrams } from "@/lib/mg";
import type { Job, SettlementResult } from "@/lib/types";

interface ReturnFormProps {
  job: Job;
  onSubmitted: (result: SettlementResult) => void;
  onCancel: () => void;
}

export function ReturnForm({ job, onSubmitted, onCancel }: ReturnFormProps) {
  const [ornamentText, setOrnamentText] = useState(
    job.returned_ornament_g ?? "50.151",
  );
  const [scrapText, setScrapText] = useState(job.returned_scrap_g ?? "2.200");
  const [returnPhoto, setReturnPhoto] = useState<File | null>(null);
  const photoInputRef = useRef<HTMLInputElement>(null);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const issuedMg = parseGrams(job.issued_weight_g) ?? (0 as Milligrams);
  const ghatMg = parseGrams(job.agreed_ghat_g) ?? (0 as Milligrams);
  const ornamentMg = parseGrams(ornamentText);
  const scrapMg = parseGrams(scrapText);

  const canPreview = ornamentMg !== null && scrapMg !== null;
  const accountedMg = canPreview ? sumMg(ornamentMg, scrapMg, ghatMg) : (0 as Milligrams);
  const varianceMg = canPreview ? diffMg(issuedMg, accountedMg) : (0 as Milligrams);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!canPreview) {
      setError("Enter valid weights up to 3 decimal places (e.g. 50.151).");
      return;
    }
    setSubmitting(true);
    setError(null);
    try {
      if (returnPhoto) {
        await api.uploadJobEvidence(job.id, returnPhoto, "return_scale", "jeweller");
      }
      const result = await api.submitReturn(job.id, {
        returned_ornament_g: ornamentText.trim(),
        returned_scrap_g: scrapText.trim(),
      });
      onSubmitted(result);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Could not record return. Try again.");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <form onSubmit={handleSubmit} className="mt-3 space-y-3 rounded-xl border border-muslin-200 bg-white p-4">
      <div className="grid gap-3 sm:grid-cols-2">
        <Field
          id={`ornament-${job.id}`}
          label="Finished Ornament (g)"
          error={ornamentText && ornamentMg === null ? "Use 0.001g precision (e.g. 50.151)" : null}
        >
          <input
            id={`ornament-${job.id}`}
            type="text"
            inputMode="decimal"
            value={ornamentText}
            onChange={(e) => setOrnamentText(e.target.value)}
            className="min-h-11 rounded-lg border border-muslin-200 bg-muslin-50 px-3 text-sm tabular-nums text-ink-900"
          />
        </Field>

        <Field
          id={`scrap-${job.id}`}
          label="Scrap / Hawa Dust (g)"
          error={scrapText && scrapMg === null ? "Use 0.001g precision (e.g. 2.200)" : null}
        >
          <input
            id={`scrap-${job.id}`}
            type="text"
            inputMode="decimal"
            value={scrapText}
            onChange={(e) => setScrapText(e.target.value)}
            className="min-h-11 rounded-lg border border-muslin-200 bg-muslin-50 px-3 text-sm tabular-nums text-ink-900"
          />
        </Field>
      </div>

      {canPreview && (
        <ReconciliationCard
          mode="preview"
          issuedMg={issuedMg}
          ornamentMg={ornamentMg}
          scrapMg={scrapMg}
          ghatMg={ghatMg}
          varianceMg={varianceMg}
        />
      )}

      {error && <Notice tone="error">{error}</Notice>}

      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <input
            ref={photoInputRef}
            type="file"
            accept="image/*"
            capture="environment"
            className="hidden"
            onChange={(e) => setReturnPhoto(e.target.files?.[0] ?? null)}
          />
          <button
            type="button"
            onClick={() => photoInputRef.current?.click()}
            className="inline-flex min-h-9 items-center gap-1.5 rounded-md border border-muslin-200 bg-muslin-50 px-3 text-xs font-medium text-ink-900 hover:bg-white cursor-pointer"
          >
            <Camera className="h-3.5 w-3.5" aria-hidden="true" />
            <span>{returnPhoto ? `Photo: ${returnPhoto.name}` : "Attach return scale photo (optional)"}</span>
          </button>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button variant="secondary" onClick={onCancel} disabled={submitting}>
            Cancel
          </Button>
          <Button type="submit" variant="confirm" loading={submitting} disabled={!canPreview}>
            {job.status === "DISPUTE_FLAGGED" ? "Submit Corrected Return" : "Submit & Reconcile"}
          </Button>
        </div>
      </div>
    </form>
  );
}
