import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import axe from "axe-core";
import { beforeEach, expect, test } from "vitest";

import type { Category, Payee, ReviewRow } from "@/lib/api";
import { newNameOf } from "@/lib/correction";
import { suggestedName } from "@/lib/payees";

import { FakeProgram, incompleteRow, openPage, reviewRow } from "./program";

const FURNITURE: Payee = {
  id: "furniture",
  name: "Sample Furniture",
  kind: "merchant",
  merchant_type: null,
  ask_each_time: false,
  is_active: true,
  revision: 1,
  aliases: [],
  category_ids: ["home"],
};
const HOME: Category = {
  id: "home",
  name: "Home",
  kind: "expense",
  description: "",
  parent_id: null,
  template_key: null,
  is_active: true,
  revision: 1,
};

let program: FakeProgram;

beforeEach(() => {
  program = new FakeProgram();
  program.accounts = [
    {
      id: "id-1",
      reference_key: "example-checking",
      name: "Checking",
      institution: "Example Bank",
      currency_code: "CAD",
      changeover_date: null,
      is_imported: true,
      is_active: true,
      revision: 1,
    },
  ];
  program.payees = [{ ...FURNITURE, id: "other", name: "Example Books" }];
  program.categories = [HOME, { ...HOME, id: "fun", name: "Fun" }];
});

/** A row of a store that no payee has. */
function newStore(id: string, other: Partial<ReviewRow> = {}): ReviewRow {
  return {
    ...incompleteRow(id),
    original_text: `SAMPLE FURNITURE ${id}`,
    cleaned_text: `sample furniture ${id}`,
    suggested_payee: "Sample Furniture",
    ...other,
  };
}

const button = (name: string | RegExp) => screen.getByRole("button", { name });
const field = (name: string) => screen.getByLabelText<HTMLSelectElement>(name);
const chosen = (name: string) => field(name).selectedOptions[0]?.textContent;

async function open(...rows: ReviewRow[]) {
  program.review = rows;
  openPage(program, "#/review");
  await screen.findByText(rows[0]?.original_text ?? "");
}

async function openForm(...rows: ReviewRow[]) {
  await open(...rows);
  if (rows.length === 1) await userEvent.click(button(/^Correct: /));
  else {
    await userEvent.click(screen.getByLabelText(/Select all/));
    await userEvent.click(button(/^Correct \(/));
  }
  await screen.findByLabelText("Payee");
}

test("the row says what the bank calls a new store, and offers to add it", async () => {
  await open(newStore("1"));
  expect(
    screen.getByText("No payee yet. The bank calls it Sample Furniture."),
  ).toBeVisible();

  await userEvent.click(button("Add Sample Furniture: SAMPLE FURNITURE 1"));

  expect(chosen("Payee")).toBe("Another name, only for this");
  expect(field("Name")).toHaveValue("Sample Furniture");
  expect(field("Just this one")).toBeChecked();
  await userEvent.click(field("Always for this payee"));
  expect(field("Name")).toHaveValue("Sample Furniture");
  expect(field("Text")).toHaveValue("sample furniture 1");
  expect(program.decisions).toEqual([]);

  await userEvent.selectOptions(field("Category"), "Home");
  await userEvent.click(button("Confirm"));
  await screen.findByText(/Your choice for Sample Furniture was saved/);
  expect(program.decisions).toHaveLength(1);
  expect(program.decisions[0]?.decision).toMatchObject({
    payee: { name: "Sample Furniture" },
    remember: { kind: "merchant", text: { text: "sample furniture 1" } },
  });
});

test("nothing is saved without a click", async () => {
  await open(newStore("1"));
  await userEvent.click(button(/^Add Sample Furniture/));
  await userEvent.click(button("Cancel"));
  await screen.findByText("SAMPLE FURNITURE 1");
  expect(program.decisions).toEqual([]);
  expect(program.payees).toHaveLength(1);
});

test("'Correct' still asks for the payee, and the name is ready", async () => {
  await openForm(newStore("1"));
  expect(field("Payee")).toHaveValue("");
  await userEvent.selectOptions(field("Payee"), "Another name, only for this");
  expect(field("Name")).toHaveValue("Sample Furniture");
});

test.each([true, false])(
  "a saved payee with that name is suggested instead (in use: %s)",
  async (is_active) => {
    program.payees.push({ ...FURNITURE, is_active });
    await open(newStore("1", { suggested_payee: "SAMPLE  furniture" }));
    expect(
      await screen.findByText(
        "No payee yet. The bank calls it SAMPLE furniture. Your payee Sample Furniture has this name.",
      ),
    ).toBeVisible();
    expect(screen.queryByRole("button", { name: /^Add / })).toBeNull();

    await userEvent.click(button(/^Use Sample Furniture: /));

    expect(field("Payee")).toHaveValue("furniture");
    // Its only category, as after choosing the payee.
    expect(chosen("Category")).toBe("Home");
    expect(program.decisions).toEqual([]);
    await userEvent.click(button("Confirm"));
    await screen.findByText("1 row corrected and confirmed.");
    expect(program.decisions[0]?.decision).toEqual({
      row_ids: ["1"],
      action: "correct",
      payee: { id: "furniture" },
      category_id: "home",
    });
  },
);

test("several rows get a name only if all have the same", async () => {
  program.payees.push(FURNITURE);
  await openForm(newStore("1"), newStore("2"));
  expect(field("Payee")).toHaveValue("furniture");
});

test("several rows with different names get none", async () => {
  await openForm(newStore("1"), newStore("2", { suggested_payee: "Other" }));
  expect(field("Payee")).toHaveValue("");
  await userEvent.selectOptions(field("Payee"), "Another name, only for this");
  expect(field("Name")).toHaveValue("");
});

test("without a name from the bank, the cleaned text gets capitals", async () => {
  await open(newStore("1", { suggested_payee: null }));
  expect(screen.getByText("No payee yet.")).toBeVisible();

  await userEvent.click(button(/^Add Sample Furniture 1: /));

  expect(field("Name")).toHaveValue("Sample Furniture 1");
  await userEvent.click(field("Always for this payee"));
  // Only the name has capitals, not the text to recognize it by.
  expect(field("Text")).toHaveValue("sample furniture 1");
});

test("without a name from the bank, a saved payee is suggested too", async () => {
  program.payees.push({ ...FURNITURE, name: "SAMPLE Furniture 1" });
  await open(newStore("1", { suggested_payee: null }));
  expect(
    await screen.findByText(
      "No payee yet. Your payee SAMPLE Furniture 1 has this name.",
    ),
  ).toBeVisible();
  expect(button(/^Use SAMPLE Furniture 1: /)).toBeVisible();
});

test.each([
  ["example hardware", "Example Hardware"],
  ["épicerie d'exemple", "Épicerie D'exemple"],
  ["example's shop", "Example's Shop"],
  ["example.com", "Example.com"],
  ["7-eleven", "7-Eleven"],
  ["a&w", "A&W"],
  ["example & sample", "Example & Sample"],
  ["studio 54 *example (2nd)", "Studio 54 *Example (2nd)"],
])("%s is suggested as %s", (text, name) => {
  expect(suggestedName(null, text)).toBe(name);
});

test("a name from the bank stays as the bank writes it", () => {
  expect(suggestedName("eXample iStore", "example")).toBe("eXample iStore");
});

test("a row that is left out gets no button", async () => {
  program.review = [newStore("1", { state: "left_out" })];
  openPage(program, "#/review");
  await userEvent.click(
    await screen.findByRole("button", { name: "Left out: 1" }),
  );
  await screen.findByText("SAMPLE FURNITURE 1");
  expect(screen.queryByRole("button", { name: /^Add / })).toBeNull();
});

test("if the texts of several payees fit, none is suggested by its name", async () => {
  program.payees.push(FURNITURE);
  const candidates = [
    { id: "furniture", name: "Sample Furniture" },
    { id: "other", name: "Example Books" },
  ];
  await openForm(
    newStore("1", {
      payee: { reason: "several_texts", candidates, text: null },
    }),
  );
  expect(field("Payee")).toHaveValue("");
});

test("a possible transfer gets no button, because it may need no payee", async () => {
  await open(newStore("1", { type: "transfer_candidate" }));
  expect(screen.getByText(/The bank calls it Sample Furniture/)).toBeVisible();
  expect(screen.queryByRole("button", { name: /^Add / })).toBeNull();
});

test("the next row does not start with a new payee", async () => {
  await open(newStore("1"), newStore("2", { suggested_payee: "Other" }));
  await userEvent.click(button(/^Add Sample Furniture/));
  await userEvent.selectOptions(field("Category"), "Home");
  await userEvent.click(
    await screen.findByRole("button", { name: "Save and next" }),
  );
  await screen.findByRole("heading", { name: "Correct SAMPLE FURNITURE 2" });
  expect(field("Payee")).toHaveValue("");
});

test("only rows without a payee get a name, and cash is called Cash", () => {
  const cash = (reason: "no_cash_payee" | "several_cash_payees") =>
    newStore("1", { payee: { reason, candidates: [], text: null } });
  expect(newNameOf([reviewRow("1", { suggested_payee: "Store" })])).toBe("");
  expect(newNameOf([cash("no_cash_payee")])).toBe("Cash");
  expect(newNameOf([cash("several_cash_payees")])).toBe("");
  const long = newStore("1", { suggested_payee: "é".repeat(90) });
  expect(newNameOf([long])).toBe("é".repeat(80));
});

test("axe finds no problem", async () => {
  const { container } = await (async () => {
    program.review = [newStore("1")];
    const page = openPage(program, "#/review");
    await screen.findByText("SAMPLE FURNITURE 1");
    return page;
  })();
  await waitFor(() => {
    expect(within(container).getByText(/The bank calls it/)).toBeVisible();
  });
  expect((await axe.run(container)).violations).toEqual([]);
});
