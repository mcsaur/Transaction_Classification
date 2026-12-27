import type { RowPayee } from "@/lib/api";

/** Says which payee a row has and why, or why it has none yet. */
export function describePayee({ reason, candidates, text }: RowPayee): string {
  const names = candidates.map((payee) => payee.name).join(", ");
  switch (reason) {
    case "text":
      switch (text?.match) {
        case "prefix":
          return `Payee: ${names}. The name starts with "${text.text}".`;
        case "contains":
          return `Payee: ${names}. The name contains "${text.text}".`;
        default:
          return `Payee: ${names}. The whole name fits.`;
      }
    case "cash":
      return `Payee: ${names}. The bank says that this is cash.`;
    case "no_match":
      return "No payee yet.";
    case "several_texts":
      return `No payee yet: several fit (${names}).`;
    case "no_cash_payee":
      return "No payee yet. The bank says that this is cash, and you have no payee for cash.";
    case "several_cash_payees":
      return `No payee yet. The bank says that this is cash, and you have several payees for cash (${names}).`;
  }
}
