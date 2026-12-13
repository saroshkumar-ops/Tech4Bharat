"use client";

import { Camera, Upload } from "lucide-react";
import { useRef, useState } from "react";
import { Button } from "@/components/ui/Button";
import { Notice } from "@/components/ui/Notice";
import { api, ApiError } from "@/lib/api";

export function EvidenceRequestCard({
  jobId,
  actorRole,
  reasonMessage,
  dark = false,
  onContinued,
}: {
  jobId: string;
  actorRole: "jeweller" | "karigar";
  reasonMessage: string;
  dark?: boolean;
  onContinued: () => void;
}) {
  const inputRef = useRef<HTMLInputElement>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const uploadAndResume = async (blob: Blob) => {
    setBusy(true);
    setError(null);
    try {
      await api.uploadJobEvidence(jobId, blob, "return_scale", actorRole);
      await api.investigateJob(jobId, actorRole);
      onContinued();
    } catch (err) {
      setError(
        err instanceof ApiError
          ? err.message
          : "Could not upload return evidence. Try again.",
      );
    } finally {
      setBusy(false);
    }
  };

  return (
    <div
      className={`rounded-md border p-3.5 space-y-3 text-xs ${
        dark
          ? "border-gold-400/40 bg-velvet-950 text-velvet-200"
          : "border-saffron-700/30 bg-saffron-100/60 text-ink-900"
      }`}
    >
      <div className="space-y-1">
        <p className={`font-bold ${dark ? "text-gold-400" : "text-saffron-700"}`}>
          Evidence Requested
        </p>
        <p className="leading-relaxed">{reasonMessage}</p>
      </div>

      <input
        ref={inputRef}
        type="file"
        accept="image/*"
        capture="environment"
        className="hidden"
        onChange={(e) => {
          const file = e.target.files?.[0];
          if (file) void uploadAndResume(file);
        }}
      />

      <div className="flex flex-wrap gap-2">
        <Button
          size="md"
          variant={dark ? "confirm" : "primary"}
          loading={busy}
          onClick={() => inputRef.current?.click()}
          icon={<Camera className="h-4 w-4" />}
        >
          Upload Return Scale Photo
        </Button>

        <Button
          size="md"
          variant="secondary"
          disabled={busy}
          onClick={() =>
            void uploadAndResume(new Blob(["sample-return-scale-50.150g"], { type: "image/jpeg" }))
          }
          icon={<Upload className="h-4 w-4" />}
        >
          Use Sample Return Photo
        </Button>
      </div>

      {error && <Notice tone="error">{error}</Notice>}
    </div>
  );
}
