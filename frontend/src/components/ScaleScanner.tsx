"use client";

import { Camera, ImagePlus, RotateCcw } from "lucide-react";
import { useRef, useState } from "react";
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
        message: "Could not read weight from photo. Retake or type manually below.",
      });
    }
  };

  const handleSampleDemoScan = async () => {
    setState({ phase: "uploading", previewUrl: "/demo/scale-54250.svg" });
    onVerifiedChange(false);
    try {
      const dummyBlob = new Blob(["demo-scale-54.250g"], { type: "image/jpeg" });
      const ocr = await api.scanScale(dummyBlob);
      setState({ phase: "review", previewUrl: "/demo/scale-54250.svg", ocr });
      onResult(ocr);
    } catch {
      setState({
        phase: "error",
        previewUrl: null,
        message: "Sample scan failed. Enter weight manually below.",
      });
    }
  };

  const reset = () => {
    setState({ phase: "idle" });
    onVerifiedChange(false);
    onClear();
  };

  const parsedMg = state.phase === "review" ? parseGrams(state.ocr.weight_grams) : null;
  const lowConfidence = state.phase === "review" && Number(state.ocr.confidence) < 0.8;

  return (
    <div className="space-y-2.5 border-y border-muslin-200 py-3">
      <div className="flex items-center justify-between gap-2">
        <span className="text-xs font-semibold text-ink-900">Scale &amp; Chit Photo</span>
        {state.phase !== "idle" && (
          <button
            type="button"
            onClick={reset}
            className="inline-flex items-center gap-1 text-xs font-semibold text-ink-600 hover:text-ink-900 cursor-pointer"
          >
            <RotateCcw className="h-3 w-3" aria-hidden="true" />
            <span>Reset</span>
          </button>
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
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            disabled={disabled}
            onClick={() => cameraInputRef.current?.click()}
            className="inline-flex min-h-9 items-center gap-1.5 rounded-md border border-ink-900 bg-velvet-950 px-3 text-xs font-semibold text-white hover:bg-velvet-900 cursor-pointer disabled:opacity-50"
          >
            <Camera className="h-3.5 w-3.5 text-gold-400" aria-hidden="true" />
            <span>Scan scale</span>
          </button>
          <button
            type="button"
            disabled={disabled}
            onClick={() => galleryInputRef.current?.click()}
            className="inline-flex min-h-9 items-center gap-1.5 rounded-md border border-muslin-200 bg-white px-3 text-xs font-semibold text-ink-900 hover:bg-muslin-50 cursor-pointer disabled:opacity-50"
          >
            <ImagePlus className="h-3.5 w-3.5" aria-hidden="true" />
            <span>Upload</span>
          </button>
          <button
            type="button"
            disabled={disabled}
            onClick={() => void handleSampleDemoScan()}
            className="inline-flex min-h-9 items-center rounded-md border border-muslin-200 bg-muslin-50 px-3 text-xs font-medium text-ink-600 hover:text-ink-900 cursor-pointer disabled:opacity-50"
          >
            Sample 54.250 g
          </button>
        </div>
      )}

      {(state.phase === "preparing" || state.phase === "uploading") && (
        <p className="text-xs font-medium text-ink-600">
          {state.phase === "preparing" ? "Preparing photo…" : "Reading scale via Gemini Vision…"}
        </p>
      )}

      {state.phase === "error" && <Notice tone="error">{state.message}</Notice>}

      {state.phase === "review" && (
        <div className="space-y-2">
          <div className="flex flex-wrap items-center gap-3">
            {state.previewUrl && (
              // eslint-disable-next-line @next/next/no-img-element
              <img
                src={state.previewUrl}
                alt="Captured digital scale"
                className="h-16 w-24 rounded border border-muslin-200 object-cover"
              />
            )}
            {parsedMg !== null && (
              <ScaleReadout label="OCR Readout" valueMg={parsedMg as Milligrams} size="sm" />
            )}
            <div className="text-xs text-ink-600">
              <p className="font-semibold text-ink-900">
                {state.ocr.ornament_type} · {state.ocr.purity_karat}
              </p>
              {state.ocr.notes && <p>{state.ocr.notes}</p>}
            </div>
          </div>

          {lowConfidence && (
            <Notice tone="warning">Uncertain reading — verify against the physical scale.</Notice>
          )}
        </div>
      )}

      <label className="flex cursor-pointer items-center gap-2 pt-1 text-xs font-medium text-ink-900">
        <input
          type="checkbox"
          checked={verified}
          onChange={(e) => onVerifiedChange(e.target.checked)}
          className="h-4 w-4 accent-verdigris-700"
        />
        <span>I checked this weight against the physical scale</span>
      </label>
    </div>
  );
}
