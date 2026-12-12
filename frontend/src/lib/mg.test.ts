import { describe, expect, it } from "vitest";
import {
  classifyVariance,
  diffMg,
  formatGrams,
  parseGrams,
  previewGhatMg,
  spokenGrams,
  sumMg,
  type Milligrams,
} from "./mg";

describe("mg precision helpers", () => {
  it("parses valid gram strings into exact integer milligrams", () => {
    expect(parseGrams("54.250")).toBe(54250);
    expect(parseGrams("54.25")).toBe(54250);
    expect(parseGrams("54")).toBe(54000);
    expect(parseGrams("0.001")).toBe(1);
    expect(parseGrams(" 12.5 ")).toBe(12500);
  });

  it("rejects invalid, negative, scientific, comma, or >3dp gram strings", () => {
    expect(parseGrams(".5")).toBeNull();
    expect(parseGrams("54.2501")).toBeNull();
    expect(parseGrams("1e3")).toBeNull();
    expect(parseGrams("-1")).toBeNull();
    expect(parseGrams("54,250")).toBeNull();
    expect(parseGrams("")).toBeNull();
  });

  it("formats round-trips and signed values accurately", () => {
    expect(formatGrams(54250 as Milligrams)).toBe("54.250");
    expect(formatGrams(1 as Milligrams)).toBe("0.001");
    expect(formatGrams(5 as Milligrams, { signed: true })).toBe("+0.005");
    expect(formatGrams(-5 as Milligrams, { signed: true })).toBe("-0.005");
    expect(formatGrams(0 as Milligrams, { signed: true })).toBe("0.000");
  });

  it("avoids floating-point drift on 0.1 + 0.2 style sums", () => {
    const a = parseGrams("0.100");
    const b = parseGrams("0.200");
    expect(a).not.toBeNull();
    expect(b).not.toBeNull();
    if (a !== null && b !== null) {
      expect(formatGrams(sumMg(a, b))).toBe("0.300");
      expect(formatGrams(diffMg(sumMg(a, b), a))).toBe("0.200");
    }
  });

  it("classifies +/-5 mg tolerance boundaries correctly", () => {
    expect(classifyVariance(0 as Milligrams)).toBe("WITHIN_TOLERANCE");
    expect(classifyVariance(5 as Milligrams)).toBe("WITHIN_TOLERANCE");
    expect(classifyVariance(-5 as Milligrams)).toBe("WITHIN_TOLERANCE");
    expect(classifyVariance(6 as Milligrams)).toBe("DEFICIT");
    expect(classifyVariance(-6 as Milligrams)).toBe("SURPLUS");
  });

  it("matches backend ROUND_HALF_EVEN ghat calculation (54.250 * 3.50% = 1.899g)", () => {
    const issued = parseGrams("54.250");
    expect(issued).not.toBeNull();
    if (issued !== null) {
      const ghat = previewGhatMg(issued, "3.50");
      expect(ghat).toBe(1899);
      expect(formatGrams(ghat as Milligrams)).toBe("1.899");
    }
  });

  it("speaks grams and milligrams for screen readers", () => {
    expect(spokenGrams(54250 as Milligrams)).toBe("54 grams 250 milligrams");
    expect(spokenGrams(10000 as Milligrams)).toBe("10 grams");
  });
});
