import type { UiLanguage } from "@/lib/types";

const LOCALE: Record<UiLanguage, string> = {
  EN: "en-IN",
  KN: "kn-IN",
  HI: "hi-IN",
  TE: "te-IN",
};

export class SpeechUnavailableError extends Error {}

function normalizeLang(language: UiLanguage | "en" | "kn" | "hi" | "te"): UiLanguage {
  return language.toUpperCase() as UiLanguage;
}

/** Resolves when speech ends. Rejects with SpeechUnavailableError if the device has no voice. */
export function speakScript(
  script: string,
  language: UiLanguage | "en" | "kn" | "hi" | "te",
): Promise<void> {
  const lang = normalizeLang(language);
  return new Promise((resolve, reject) => {
    const synth = typeof window !== "undefined" ? window.speechSynthesis : undefined;
    if (!synth) {
      reject(new SpeechUnavailableError("Speech synthesis is not supported."));
      return;
    }

    const voices = synth.getVoices();
    const short = lang.toLowerCase();
    if (voices.length > 0 && !voices.some((v) => v.lang.toLowerCase().startsWith(short))) {
      reject(new SpeechUnavailableError(`No ${lang} voice installed.`));
      return;
    }

    const utterance = new SpeechSynthesisUtterance(script);
    utterance.lang = LOCALE[lang];
    utterance.rate = 0.9;
    utterance.onend = () => resolve();
    utterance.onerror = () => reject(new SpeechUnavailableError("Speech failed."));
    synth.cancel();
    synth.speak(utterance);
  });
}

const AFFIRMATIVES: Record<UiLanguage, readonly string[]> = {
  EN: ["yes", "yeah", "confirm", "agreed", "ok", "okay"],
  KN: ["ಹೌದು", "ಸರಿ", "ಒಪ್ಪಿದೆ", "haudu", "houdu"],
  HI: ["हाँ", "हां", "जी", "ठीक है", "haan", "han"],
  TE: ["అవును", "సరే", "ఒప్పుకున్నాను", "avunu"],
};

const COMMON_AFFIRMATIVES = ["yes", "yeah", "ok", "okay"] as const;
const NEGATIVES = ["ಇಲ್ಲ", "नहीं", "नही", "కాదు", "లేదు", "no", "not", "nahi", "illa"] as const;

const tokenise = (text: string): string[] =>
  text
    .normalize("NFC")
    .toLowerCase()
    .replace(/[.,!?।“”"']/g, " ")
    .split(/\s+/)
    .filter(Boolean);

/** True only for a clear "yes". Any negative word wins, so "haudu illa" never signs. */
export function isAffirmative(transcript: string, language: UiLanguage): boolean {
  const tokens = tokenise(transcript);
  if (tokens.length === 0) return false;
  if (tokens.some((t) => (NEGATIVES as readonly string[]).includes(t))) return false;
  const phrase = tokens.join(" ");
  return [...AFFIRMATIVES[language], ...COMMON_AFFIRMATIVES].some((word) =>
    word.includes(" ") ? phrase.includes(word) : tokens.includes(word),
  );
}

interface RecognitionResultEvent {
  results: ArrayLike<ArrayLike<{ transcript: string }>>;
}

interface Recognition {
  lang: string;
  interimResults: boolean;
  maxAlternatives: number;
  onresult: ((e: RecognitionResultEvent) => void) | null;
  onerror: (() => void) | null;
  onend: (() => void) | null;
  start(): void;
  stop(): void;
}

type RecognitionCtor = new () => Recognition;

export function isRecognitionSupported(): boolean {
  return (
    typeof window !== "undefined" &&
    ("SpeechRecognition" in window || "webkitSpeechRecognition" in window)
  );
}

/** Hold-to-speak: start() on press, stop() on release. Resolves with transcript ("" if silent). */
export function createRecogniser(language: UiLanguage) {
  const win = window as unknown as {
    SpeechRecognition?: RecognitionCtor;
    webkitSpeechRecognition?: RecognitionCtor;
  };
  const Ctor = win.SpeechRecognition ?? win.webkitSpeechRecognition;
  if (!Ctor) {
    return {
      start: () => undefined,
      stop: () => undefined,
      result: Promise.resolve(""),
    };
  }

  const recognition = new Ctor();
  recognition.lang = LOCALE[language];
  recognition.interimResults = false;
  recognition.maxAlternatives = 3;

  const result = new Promise<string>((resolve) => {
    let settled = false;
    const finish = (value: string) => {
      if (!settled) {
        settled = true;
        resolve(value);
      }
    };
    recognition.onresult = (e) => {
      const joined = Array.from(e.results[0] ?? [])
        .map((alt) => alt.transcript)
        .join(" ");
      finish(joined);
    };
    recognition.onerror = () => finish("");
    recognition.onend = () => finish("");
  });

  return {
    start: () => recognition.start(),
    stop: () => recognition.stop(),
    result,
  };
}
