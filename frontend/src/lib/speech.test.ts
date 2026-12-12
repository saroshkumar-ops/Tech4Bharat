import { describe, expect, it } from "vitest";
import { isAffirmative } from "./speech";

describe("vernacular affirmation matcher", () => {
  it("accepts clear affirmatives in KN, HI, TE, and English", () => {
    expect(isAffirmative("ಹೌದು", "KN")).toBe(true);
    expect(isAffirmative("haudu", "KN")).toBe(true);
    expect(isAffirmative("हाँ", "HI")).toBe(true);
    expect(isAffirmative("అవును", "TE")).toBe(true);
    expect(isAffirmative("ok", "KN")).toBe(true);
  });

  it("rejects mixed negatives, empty input, and partial substring collisions", () => {
    expect(isAffirmative("haudu illa", "KN")).toBe(false);
    expect(isAffirmative("नहीं हाँ", "HI")).toBe(false);
    expect(isAffirmative("", "TE")).toBe(false);
    expect(isAffirmative("have", "HI")).toBe(false);
  });
});
