"use client";

import { Camera, CheckCircle2, ImagePlus, RotateCcw } from "lucide-react";
import { useRef, useState } from "react";
import { Button } from "@/components/ui/Button";
import { Notice } from "@/components/ui/Notice";
import { ScaleReadout } from "@/components/ui/ScaleReadout";
import { api } from "@/lib/api";
import { parseGrams, type Milligrams } from "@/lib/mg";
import type { OcrResult } from "@/lib/types";

type ScanState =
  | { phase: "idle" }
  | { phase: "preparing" }
  | { phase: "uploading"; previewUrl: string }
  | { phase: "review"; previewUrl: string; ocr: OcrResult }
  | { phase: "error"; previewUrl: string | null; message: string };

interface ScaleScannerProps {
  verified: boolean;
  onVerifiedChange: (checked: boolean) => void;
  onResult: (ocr: OcrResult) => void;
  onClear: () => void;
  disabled?: boolean;
}

async function downscaleToJpeg(file: File): Promise<Blob> {
  if (typeof createImageBitmap !== "function") return file;
  const bitmap = await createImageBitmap(file, { imageOrientation: "from-image" });
  const maxSide = 1600;
  const scale = Math.min(1, maxSide / Math.max(bitmap.width, bitmap.height));
  const width = Math.max(1, Math.round(bitmap.width * scale));
  const height = Math.max(1, Math.round(bitmap.height * scale));

  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  const ctx = canvas.getContext("2d");
  if (!ctx) {
    bitmap.close();
    return file;
  }
  ctx.drawImage(bitmap, 0, 0, width, height);
  bitmap.close();

  return new Promise<Blob>((resolve) => {
    canvas.toBlob((blob) => resolve(blob ?? file), "image/jpeg", 0.85);
  });
}

export function ScaleScanner({
  verified,
  onVerifiedChange,
  onResult,
  onClear,
  disabled = false,
}: ScaleScannerProps) {
  const [state, setState] = useState<ScanState>({ phase: "idle" });
  const cameraInputRef = useRef<HTMLInputElement>(null);
  const galleryInputRef = useRef<HTMLInputElement>(null);

  const handleFile = async (file: File | undefined) => {
    if (!file) return;
    setState({ phase: "preparing" });
    onVerifiedChange(false);

    const previewUrl = URL.createObjectURL(file);
    try {
      const prepared = await downscaleToJpeg(file);
      setState({ phase: "uploading", previewUrl });
      const ocr = await api.scanScale(prepared);
      setState({ phase: "review", previewUrl, ocr });
      onResult(ocr);
    } catch {
      setState({
        phase: "error",
        previewUrl,
        message:
          "Could not read a weight from this photo. Retake with the scale display filling the frame, or enter the weight manually below.",
      });
    }
  };

  const handleSampleDemoScan = async () => {
    setState({ phase: "uploading", previewUrl: "" });
    onVerifiedChange(false);
    try {
      const dummyBlob = new Blob(["demo-scale-54.250g"], { type: "image/jpeg" });
      const ocr = await api.scanScale(dummyBlob);
      setState({ phase: "review", previewUrl: "", ocr });
      onResult(ocr);
    } catch {
      setState({
        phase: "error",
        previewUrl: null,
        message: "Sample scan failed. Enter the weight manually below.",
      });
    }
  };

  const reset = () => {
    setState({ phase: "idle" });
    onVerifiedChange(false);
    onClear();
  };

  const parsedMg =
    state.phase === "review" ? parseGrams(state.ocr.weight_grams) : null;
  const lowConfidence =
    state.phase === "review" && Number(state.ocr.confidence) < 0.8;

  return (
    <div className="rounded-xl border border-muslin-200 bg-muslin-50 p-4 space-y-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <p className="text-sm font-semibold text-ink-900">1. Scale &amp; Order Chit Scan</p>
          <p className="text-xs text-ink-600">
            Zero hardware cost — snap the digital scale display and paper slip.
          </p>
        </div>
        {state.phase !== "idle" && (
          <Button variant="secondary" size="md" onClick={reset} icon={<RotateCcw className="h-4 w-4" />}>
            Retake
          </Button>
        )}
      </div>

      <input
        ref={cameraInputRef}
        type="file"
        accept="image/*"
        capture="environment"
        className="hidden"
        onChange={(e) => void handleFile(e.target.files?.[0])}
      />
      <input
        ref={galleryInputRef}
        type="file"
        accept="image/*"
        className="hidden"
        onChange={(e) => void handleFile(e.target.files?.[0])}
      />

      {state.phase === "idle" && (
        <div className="flex flex-wrap gap-2.5">
          <Button
            variant="primary"
            disabled={disabled}
            onClick={() => cameraInputRef.current?.click()}
            icon={<Camera className="h-4 w-4" />}
          >
            Scan scale and chit
          </Button>
          <Button
            variant="secondary"
            disabled={disabled}
            onClick={() => galleryInputRef.current?.click()}
            icon={<ImagePlus className="h-4 w-4" />}
          >
            Choose from gallery
          </Button>
          <Button variant="secondary" disabled={disabled} onClick={() => void handleSampleDemoScan()}>
            Sample scan (54.250 g)
          </Button>
        </div>
      )}

      {(state.phase === "preparing" || state.phase === "uploading") && (
        <Notice tone="info" title={state.phase === "preparing" ? "Preparing image…" : "Reading scale via Gemini Vision…"}>
          Extracting milligram weight, purity, and ornament category.
        </Notice>
      )}

      {state.phase === "error" && (
        <Notice tone="error" title="Scan did not read cleanly">
          {state.message}
        </Notice>
      )}

      {state.phase === "review" && (
        <div className="space-y-3">
          <div className="flex flex-wrap items-center gap-4">
            {state.previewUrl && (
              // eslint-disable-next-line @next/next/no-img-element
              <img
                src={state.previewUrl}
                alt="Captured digital scale and order chit"
                className="h-24 w-32 rounded-lg border border-muslin-200 object-cover"
              />
            )}
            {parsedMg !== null && (
              <ScaleReadout label="OCR Scale Reading" valueMg={parsedMg as Milligrams} size="md" />
            )}
            <div className="min-w-44 flex-1 space-y-1 text-xs text-ink-600">
              <p className="font-semibold text-ink-900">
                Suggested: {state.ocr.ornament_type} · {state.ocr.purity_karat}
              </p>
              {state.ocr.notes && <p>{state.ocr.notes}</p>}
              <p>Confidence: {Math.round(Number(state.ocr.confidence) * 100)}%</p>
            </div>
          </div>

          {lowConfidence && (
            <Notice tone="warning">
              The scale reading may be uncertain. Check it carefully against the physical scale.
            </Notice>
          )}
        </div>
      )}

      {/* Required human verification gate */}
      <label className="flex min-h-11 cursor-pointer items-center gap-2.5 rounded-lg border border-muslin-200 bg-white px-3 py-2 text-sm font-medium text-ink-900">
        <input
          type="checkbox"
          checked={verified}
          onChange={(e) => onVerifiedChange(e.target.checked)}
          className="h-4 w-4 accent-verdigris-700"
        />
        <CheckCircle2 className="h-4 w-4 text-verdigris-700 shrink-0" aria-hidden="true" />
        <span>I checked this weight against the scale</span>
      </label>
    </div>
  );
}
