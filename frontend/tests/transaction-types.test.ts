import { describe, expect, test } from "vitest";

import {
  TYPE_NAMES,
  whyThisType,
  type TransactionType,
} from "@/lib/transaction-types";

const pattern = {
  field: "original_description" as const,
  op: "starts_with" as const,
  value: "SHOP REFUND",
  direction: null,
  ask_each_time: false,
  suggested_kind: null,
};

describe("why a row has its type", () => {
  test("names the pattern that decided", () => {
    expect(
      whyThisType("refund", {
        source: "profile_pattern",
        direction: "money_in",
        pattern,
      }),
    ).toBe('The text starts with "SHOP REFUND", so it is a refund.');
  });

  test("names the bank's category, the test and the direction", () => {
    expect(
      whyThisType("income", {
        source: "profile_pattern",
        direction: "money_in",
        pattern: {
          field: "bank_category",
          op: "eq",
          value: "Paycheck",
          direction: "money_in",
          ask_each_time: false,
          suggested_kind: null,
        },
      }),
    ).toBe(
      'The bank\'s category is "Paycheck" and money came in, so it is income.',
    );
  });

  test.each<[TransactionType, "money_out" | "money_in", string]>([
    ["expense", "money_out", "Assumed to be spending, because money went out."],
    ["income", "money_in", "Assumed to be income, because money came in."],
    ["unknown", "money_in", "The type is unknown, because money came in."],
  ])("says when the type is only assumed: %s", (type, direction, text) => {
    expect(
      whyThisType(type, { source: "fallback", direction, pattern: null }),
    ).toBe(text);
  });

  test("explains a zero amount", () => {
    expect(
      whyThisType("unknown", {
        source: "zero_amount",
        direction: null,
        pattern: null,
      }),
    ).toBe("No money moved, so the type is unknown.");
  });

  test("never shows a probability", () => {
    for (const type of Object.keys(TYPE_NAMES) as TransactionType[]) {
      const text = whyThisType(type, {
        source: "profile_pattern",
        direction: "money_out",
        pattern,
      });
      expect(text).not.toMatch(/%|\d/);
      expect(TYPE_NAMES[type]).not.toBe("");
    }
  });

  test("calls a transfer only possible", () => {
    expect(TYPE_NAMES.transfer_candidate).toBe("Possible transfer");
  });
});
