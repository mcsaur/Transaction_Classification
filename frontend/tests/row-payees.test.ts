import { describe, expect, test } from "vitest";

import type { RowPayee } from "@/lib/api";
import { describePayee } from "@/lib/row-payees";

const PETS = { id: "1", name: "Example Pets" };
const BOOKS = { id: "2", name: "Example Books" };
const START = {
  match: "prefix",
  text: "example",
  institution: null,
} as const;

describe("the payee of a row in words", () => {
  test.each<[RowPayee, string]>([
    [
      { reason: "text", candidates: [PETS], text: START },
      'Payee: Example Pets. The name starts with "example".',
    ],
    [
      {
        reason: "text",
        candidates: [PETS],
        text: { ...START, match: "exact" },
      },
      "Payee: Example Pets. The whole name fits.",
    ],
    [
      {
        reason: "text",
        candidates: [PETS],
        text: { ...START, match: "contains" },
      },
      'Payee: Example Pets. The name contains "example".',
    ],
    [
      { reason: "cash", candidates: [PETS], text: null },
      "Payee: Example Pets. The bank says that this is cash.",
    ],
    [{ reason: "no_match", candidates: [], text: null }, "No payee yet."],
    [
      { reason: "several_texts", candidates: [PETS, BOOKS], text: START },
      "No payee yet: several fit (Example Pets, Example Books).",
    ],
    [
      { reason: "no_cash_payee", candidates: [], text: null },
      "No payee yet. The bank says that this is cash, and you have no payee for cash.",
    ],
    [
      { reason: "several_cash_payees", candidates: [PETS, BOOKS], text: null },
      "No payee yet. The bank says that this is cash, and you have several payees for cash (Example Pets, Example Books).",
    ],
  ])("%o", (payee, sentence) => {
    expect(describePayee(payee)).toBe(sentence);
  });
});
