import { describe, expect, it } from "vitest";
import { formatInr, formatRupeesInput, parseRupees, type Paise } from "./money";

describe("money precision helpers", () => {
  it("parses valid rupee strings into integer paise", () => {
    expect(parseRupees("4500.00")).toBe(450000);
    expect(parseRupees("1250.5")).toBe(125050);
    expect(parseRupees("999")).toBe(99900);
  });

  it("rejects invalid rupee inputs", () => {
    expect(parseRupees("-50")).toBeNull();
    expect(parseRupees("12.345")).toBeNull();
    expect(parseRupees("")).toBeNull();
  });

  it("formats INR cleanly", () => {
    expect(formatRupeesInput(450050 as Paise)).toBe("4500.50");
    expect(formatInr(450000 as Paise)).toContain("4,500.00");
  });
});
