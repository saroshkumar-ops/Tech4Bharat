"use client";

import { CheckCircle2, Mic, Square, Volume2, VolumeX } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import useSWR from "swr";
import { WastageBadge } from "@/components/WastageBadge";
import { Button } from "@/components/ui/Button";
import { Notice } from "@/components/ui/Notice";
import { ScaleReadout } from "@/components/ui/ScaleReadout";
import { api } from "@/lib/api";
import { formatDueLabel, shortHash } from "@/lib/format";
import { useT } from "@/lib/i18n";
import { parseGrams, type Milligrams } from "@/lib/mg";
import { formatInr, parseRupees, type Paise } from "@/lib/money";
import {
  createRecogniser,
  isAffirmative,
  isRecognitionSupported,
  speakScript,
  SpeechUnavailableError,
} from "@/lib/speech";
import type { Job, PolicyCheck, UiLanguage, VoiceContract } from "@/lib/types";

type PlaybackState = "idle" | "loading" | "playing" | "unavailable";

export function useContractAudio(voice: VoiceContract | undefined) {
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const [state, setState] = useState<PlaybackState>("idle");
  const [hasPlayed, setHasPlayed] = useState(false);

  const stop = useCallback(() => {
    audioRef.current?.pause();
    audioRef.current = null;
    if (typeof window !== "undefined") {
      window.speechSynthesis?.cancel();
    }
    setState("idle");
  }, []);

  useEffect(() => stop, [stop, voice?.script_sha256]);

  const play = useCallback(async () => {
    if (!voice) return;
    stop();
    setState("loading");
    const finished = () => {
      setHasPlayed(true);
      setState("idle");
    };

    if (voice.audio_url) {
      try {
        const audio = new Audio(voice.audio_url);
        audioRef.current = audio;
        audio.onended = finished;
        await audio.play();
        setState("playing");
        return;
      } catch {
        // Network/codec failure falls through to browser speech synthesis.
      }
    }

    try {
      setState("playing");
      await speakScript(voice.script, voice.language);
      finished();
    } catch (error) {
      if (!(error instanceof SpeechUnavailableError)) throw error;
      setState("unavailable");
    }
  }, [voice, stop]);

  return { state, hasPlayed, play, stop };
}

interface AudioContractProps {
  job: Job;
  language: UiLanguage;
  mode: "sign" | "preview";
  onConfirm?: (method: "tap" | "voice", voiceTranscript?: string) => Promise<void>;
}

export function AudioContract({ job, language, mode, onConfirm }: AudioContractProps) {
  const t = useT(language);
  const [confirming, setConfirming] = useState(false);
  const [holdingMic, setHoldingMic] = useState(false);
  const [micHint, setMicHint] = useState<string | null>(null);
  const recogniserRef = useRef<ReturnType<typeof createRecogniser> | null>(null);

  const { data: voice, isLoading: voiceLoading } = useSWR(
    ["voice", job.id, language],
    () => api.getVoice(job.id, language),
    { keepPreviousData: true },
  );

  const { state: audioState, play, stop } = useContractAudio(voice);

  const issuedMg = (parseGrams(job.issued_weight_g) ?? 0) as Milligrams;
  const wagePaise = (parseRupees(job.piece_rate_wage) ?? 0) as Paise;

  const policyCheck: PolicyCheck = {
    status: job.wastage_status,
    band_min_pct: job.agreed_ghat_pct,
    band_max_pct: job.agreed_ghat_pct,
    agreed_ghat_g: job.agreed_ghat_g,
    message: job.wastage_note,
  };

  const handleTapConfirm = async () => {
    if (!onConfirm) return;
    setConfirming(true);
    setMicHint(null);
    try {
      await onConfirm("tap");
    } finally {
      setConfirming(false);
    }
  };

  const startHoldMic = () => {
    setMicHint(null);
    const rec = createRecogniser(language);
    recogniserRef.current = rec;
    setHoldingMic(true);
    rec.start();
  };

  const endHoldMic = async () => {
    const rec = recogniserRef.current;
    if (!rec || !holdingMic) return;
    setHoldingMic(false);
    rec.stop();
    const transcript = await rec.result;
    if (isAffirmative(transcript, language)) {
      if (onConfirm) {
        setConfirming(true);
        try {
          await onConfirm("voice", transcript);
        } finally {
          setConfirming(false);
        }
      }
    } else {
      setMicHint("Didn't catch “Yes”. Tap the green Confirm button below.");
    }
  };

  const canRecognize = typeof window !== "undefined" && isRecognitionSupported();

  return (
    <article className="rounded-2xl border border-velvet-700 bg-velvet-900 p-5 text-white space-y-4">
      <div className="flex flex-wrap items-start justify-between gap-2">
        <div>
          <p className="text-sm font-semibold text-gold-400" lang={language.toLowerCase()}>
            {t("needsYourOk")}
          </p>
          <h2 className="text-xl font-bold text-white">
            {job.ornament_type} · {job.jeweller_name ?? "Lakshmi Jewellers"}
          </h2>
        </div>
        <span className="rounded-lg border border-velvet-700 bg-velvet-950 px-2.5 py-1 font-mono text-xs text-velvet-200">
          {shortHash(job.issue_hash, 8)}
        </span>
      </div>

      <ScaleReadout label={t("goldIssued")} valueMg={issuedMg} size="lg" className="w-full" />

      <div className="grid grid-cols-2 gap-3 rounded-xl border border-velvet-700 bg-velvet-950 p-3.5 text-base">
        <div>
          <p className="text-xs text-velvet-200" lang={language.toLowerCase()}>
            {t("purity")}
          </p>
          <p className="font-semibold text-white">{job.purity_karat}</p>
        </div>
        <div>
          <p className="text-xs text-velvet-200" lang={language.toLowerCase()}>
            {t("ghat")}
          </p>
          <p className="font-semibold tabular-nums text-white">
            {job.agreed_ghat_pct}% ({job.agreed_ghat_g} g)
          </p>
        </div>
        <div>
          <p className="text-xs text-velvet-200" lang={language.toLowerCase()}>
            {t("wage")}
          </p>
          <p className="font-semibold tabular-nums text-gold-400">{formatInr(wagePaise)}</p>
        </div>
        <div>
          <p className="text-xs text-velvet-200" lang={language.toLowerCase()}>
            {t("dueDate")}
          </p>
          <p className="font-semibold text-white">{formatDueLabel(job.due_date)}</p>
        </div>
      </div>

      <WastageBadge
        check={policyCheck}
        labels={{
          GREEN: t("usualRange"),
          AMBER: t("edgeRange"),
          RED: t("outsideRange"),
        }}
      />

      {/* Audio Listen + Transcript */}
      <div className="space-y-3 rounded-xl border border-velvet-700 bg-velvet-950 p-4">
        <Button
          size="xl"
          variant="secondary"
          className="w-full"
          disabled={!voice || audioState === "loading"}
          onClick={() => (audioState === "playing" ? stop() : void play())}
          icon={
            audioState === "playing" ? (
              <Square className="h-5 w-5" />
            ) : (
              <Volume2 className="h-5 w-5" />
            )
          }
        >
          <span lang={language.toLowerCase()}>
            {audioState === "playing" ? t("stopListening") : t("listen")}
          </span>
        </Button>

        {audioState === "unavailable" && (
          <Notice tone="info">
            <span className="inline-flex items-center gap-1.5">
              <VolumeX className="h-4 w-4 shrink-0" aria-hidden="true" />
              Read the terms below — audio is unavailable on this device.
            </span>
          </Notice>
        )}

        <p
          lang={language.toLowerCase()}
          className={`text-lg leading-relaxed text-white transition-opacity ${
            voiceLoading ? "opacity-60" : "opacity-100"
          }`}
        >
          {voice?.script ?? job.voice_script ?? "Loading contract terms…"}
        </p>
      </div>

      {mode === "sign" && (
        <div className="space-y-2.5 pt-1" aria-live="polite">
          <Button
            size="xl"
            variant="confirm"
            loading={confirming}
            onClick={() => void handleTapConfirm()}
            icon={<CheckCircle2 className="h-6 w-6" />}
            className="w-full"
          >
            <span lang={language.toLowerCase()}>{t("confirm")}</span>
          </Button>

          {canRecognize && (
            <Button
              size="xl"
              variant="secondary"
              disabled={confirming}
              onPointerDown={startHoldMic}
              onPointerUp={() => void endHoldMic()}
              onPointerCancel={() => void endHoldMic()}
              icon={<Mic className="h-5 w-5" />}
              className="w-full"
            >
              <span lang={language.toLowerCase()}>
                {holdingMic ? "Listening…" : t("holdToSpeak")}
              </span>
            </Button>
          )}

          {micHint && <Notice tone="warning">{micHint}</Notice>}
        </div>
      )}
    </article>
  );
}
