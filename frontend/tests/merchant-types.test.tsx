import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test } from "vitest";

import type { Payee } from "@/lib/api";
import { MERCHANT_TYPES } from "@/lib/merchant-types";

import { FakeProgram, openPage } from "./program";

const PETS: Payee = {
  id: "pets",
  name: "Example Pets",
  kind: "merchant",
  merchant_type: null,
  ask_each_time: false,
  is_active: true,
  category_ids: [],
  aliases: [],
  revision: 4,
};

const CAFE: Payee = {
  ...PETS,
  id: "cafe",
  name: "Example Corner",
  merchant_type: "cafe",
};

let program: FakeProgram;

beforeEach(() => {
  program = new FakeProgram();
  program.payees = [PETS, CAFE];
});

async function openForm(name: string) {
  openPage(program, "#/payees");
  await userEvent.click(await screen.findByRole("button", { name }));
}

function field(name: string) {
  return screen.getByLabelText<HTMLSelectElement>(name);
}

async function save() {
  await userEvent.click(screen.getByRole("button", { name: "Save" }));
  await screen.findByText(/was saved\.$/);
  return program.changes[0]?.change;
}

test("the list shows the type of the payees that have one", async () => {
  openPage(program, "#/payees");

  expect(
    await screen.findByText("Store or other company · Café"),
  ).toBeVisible();
  expect(screen.getByText("Store or other company")).toBeVisible();
});

test("the 29 types are sorted by name, after the one for none", async () => {
  await openForm("Add payee");

  const names = within(field("Merchant type"))
    .getAllByRole("option")
    .map((one) => one.textContent);
  expect(names).toHaveLength(30);
  expect(names[0]).toBe("Not chosen");
  expect(names.slice(1, 6)).toEqual([
    "Beauty supplies",
    "Books, toys and hobbies",
    "Café",
    "Cannabis store",
    "Car repair, parts and washing",
  ]);
  expect(names.at(-1)).toBe("Utilities, phone and internet");
  expect(new Set(MERCHANT_TYPES.map(([, name]) => name)).size).toBe(29);
});

test("it is optional for a new payee", async () => {
  await openForm("Add payee");
  expect(field("Merchant type")).toHaveValue("");
  await userEvent.type(field("Name"), "Example Toys");

  expect(await save()).toMatchObject({ merchant_type: null });
});

test("a new payee gets the chosen one", async () => {
  await openForm("Add payee");
  await userEvent.type(field("Name"), "Example Burgers");
  await userEvent.selectOptions(field("Merchant type"), "Fast food");

  expect(await save()).toMatchObject({ merchant_type: "fast_food" });
});

test("a saved one is shown and can be taken away", async () => {
  await openForm("Change Example Corner");
  expect(field("Merchant type")).toHaveValue("cafe");
  await userEvent.selectOptions(field("Merchant type"), "Not chosen");

  expect(await save()).toMatchObject({ merchant_type: null });
});

test.each(["Person", "Own account", "Cash"])(
  "a payee of the kind %s has none",
  async (kind) => {
    await openForm("Change Example Corner");
    await userEvent.selectOptions(field("Kind"), kind);
    expect(screen.queryByLabelText("Merchant type")).toBeNull();

    expect(await save()).toMatchObject({ merchant_type: null });
  },
);

test("trying another kind does not lose the choice", async () => {
  await openForm("Change Example Corner");
  await userEvent.selectOptions(field("Kind"), "Person");
  await userEvent.selectOptions(field("Kind"), "Payment service");
  expect(field("Merchant type")).toHaveValue("cafe");

  expect(await save()).toMatchObject({ merchant_type: "cafe" });
});
