/** Whole paise. 1 INR = 100 paise. Integer-only currency math. */
export type Paise = number & { readonly __unit: "paise" };

const RUPEES_PATTERN = /^\d{1,8}(?:\.\d{1,2})?$/;

const inrFormatter = new Intl.NumberFormat("en-IN", {
  style: "currency",
  currency: "INR",
  minimumFractionDigits: 2,
  maximumFractionDigits: 2,
});

export function parseRupees(input: string): Paise | null {
  const text = input.trim();
  if (!RUPEES_PATTERN.test(text)) return null;
  const [whole, fraction = ""] = text.split(".");
  return (Number(whole) * 100 + Number(fraction.padEnd(2, "0"))) as Paise;
}

export function formatRupeesInput(paise: Paise): string {
  const abs = Math.abs(paise);
  return `${Math.floor(abs / 100)}.${String(abs % 100).padStart(2, "0")}`;
}

export function formatInr(paise: Paise): string {
  return inrFormatter.format(paise / 100);
}
