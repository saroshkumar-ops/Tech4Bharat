/** Whole milligrams. 1 g = 1000 mg. A branded integer so grams and milligrams cannot be mixed up. */
export type Milligrams = number & { readonly __unit: "mg" };

/** Mirrors the server's reconciliation tolerance. Used for previews only; the server decides. */
export const TOLERANCE_MG = 5 as Milligrams;

const GRAMS_PATTERN = /^\d{1,6}(?:\.\d{1,3})?$/;

/** "54.250" -> 54250. Returns null for anything that is not a plain gram value with at most 3 decimals. */
export function parseGrams(input: string): Milligrams | null {
  const text = input.trim();
  if (!GRAMS_PATTERN.test(text)) return null;
  const [whole, fraction = ""] = text.split(".");
  return (Number(whole) * 1000 + Number(fraction.padEnd(3, "0"))) as Milligrams;
}

/** 54250 -> "54.250". Always three decimals. */
export function formatGrams(mg: Milligrams, { signed = false } = {}): string {
  const sign = mg < 0 ? "-" : signed && mg > 0 ? "+" : "";
  const abs = Math.abs(mg);
  return `${sign}${Math.floor(abs / 1000)}.${String(abs % 1000).padStart(3, "0")}`;
}

/** For screen readers: "54 grams 250 milligrams". */
export function spokenGrams(mg: Milligrams): string {
  const abs = Math.abs(mg);
  const grams = Math.floor(abs / 1000);
  const milligrams = abs % 1000;
  const sign = mg < 0 ? "minus " : "";
  return milligrams === 0 ? `${sign}${grams} grams` : `${sign}${grams} grams ${milligrams} milligrams`;
}

export const sumMg = (...values: Milligrams[]): Milligrams =>
  values.reduce((total, v) => (total + v) as Milligrams, 0 as Milligrams);

export const diffMg = (a: Milligrams, b: Milligrams): Milligrams => (a - b) as Milligrams;

/** Compute ROUND_HALF_EVEN ghat in mg from issued_mg and percentage string (e.g. "3.50"). */
export function previewGhatMg(issuedMg: Milligrams, pctText: string): Milligrams | null {
  const trimmed = pctText.trim();
  if (!/^\d{1,2}(?:\.\d{1,2})?$/.test(trimmed)) return null;
  const [whole, frac = ""] = trimmed.split(".");
  const basisPoints = Number(whole) * 100 + Number(frac.padEnd(2, "0")); // 3.50% -> 350
  const numerator = issuedMg * basisPoints;
  const quotient = Math.floor(numerator / 10000);
  const remainder = numerator % 10000;
  const rounded =
    remainder > 5000 || (remainder === 5000 && quotient % 2 === 1) ? quotient + 1 : quotient;
  return rounded as Milligrams;
}

export type VarianceClass = "WITHIN_TOLERANCE" | "DEFICIT" | "SURPLUS";

/** variance = issued - accounted for. Positive means gold is missing. */
export function classifyVariance(varianceMg: Milligrams): VarianceClass {
  if (Math.abs(varianceMg) <= TOLERANCE_MG) return "WITHIN_TOLERANCE";
  return varianceMg > 0 ? "DEFICIT" : "SURPLUS";
}
