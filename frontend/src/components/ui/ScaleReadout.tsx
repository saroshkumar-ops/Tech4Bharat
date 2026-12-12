import { formatGrams, spokenGrams, type Milligrams } from "@/lib/mg";

type Tone = "neutral" | "ok" | "alert";
type Size = "sm" | "md" | "lg";

const TONE: Record<Tone, string> = {
  neutral: "text-gold-400",
  ok: "text-verdigris-300",
  alert: "text-madder-300",
};

const SIZE: Record<Size, string> = {
  sm: "text-2xl px-3.5 py-2",
  md: "text-4xl px-4 py-3",
  lg: "text-[3.5rem] leading-none px-5 py-4",
};

interface ScaleReadoutProps {
  label: string;
  valueMg: Milligrams;
  tone?: Tone;
  size?: Size;
  signed?: boolean;
  className?: string;
}

export function ScaleReadout({
  label,
  valueMg,
  tone = "neutral",
  size = "md",
  signed = false,
  className = "",
}: ScaleReadoutProps) {
  const [whole, fraction] = formatGrams(valueMg, { signed }).split(".");
  return (
    <figure
      role="img"
      aria-label={`${label}: ${spokenGrams(valueMg)}`}
      className={`inline-flex flex-col gap-0.5 rounded-xl bg-velvet-950 shadow-[inset_0_2px_8px_rgba(0,0,0,0.6)] border border-velvet-700/60 ${className}`}
    >
      <figcaption className="px-4 pt-2.5 text-xs font-medium text-velvet-200">{label}</figcaption>
      <p aria-hidden className={`font-semibold tabular-nums ${SIZE[size]} ${TONE[tone]}`}>
        {whole}
        <span className="opacity-70">.{fraction}</span>
        <span className="ml-1.5 text-[0.42em] font-normal text-velvet-200">g</span>
      </p>
    </figure>
  );
}
