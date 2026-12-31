import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test } from "vitest";

import type { Payee } from "@/lib/api";

import { FakeProgram, openPage, payeeDefault, refuse } from "./program";

const SAM: Payee = {
  id: "sam",
  name: "Sam Sample",
  kind: "person",
  merchant_type: null,
  ask_each_time: true,
  is_active: true,
  category_ids: [],
  aliases: [],
  revision: 3,
};

const COPIES = ["settings-before-0004.db", "settings-before-0005.db"];
const NO_WAY_BACK =
  /you cannot go back to your settings from before an upgrade/;

let program: FakeProgram;

beforeEach(() => {
  program = new FakeProgram();
  program.payees = [SAM, { ...SAM, id: "other", name: "Other" }];
  program.copies = COPIES;
});

async function press(name: string) {
  await userEvent.click(await screen.findByRole("button", { name }));
}

/** Opens the question. The copies are known by then. */
async function askToDelete() {
  openPage(program, "#/payees");
  if (program.copies.length > 0)
    await screen.findByText("Copies of your settings");
  await press("Delete Sam Sample");
  return within(await screen.findByRole("alertdialog"));
}

test("deleting a payee keeps the copies unless the user chooses otherwise", async () => {
  const question = await askToDelete();
  expect(question.getByText(/can still contain the name/)).toBeVisible();
  expect(question.getByText(NO_WAY_BACK)).toBeVisible();
  expect(question.getByRole("checkbox")).not.toBeChecked();
  expect(question.getByRole("button", { name: "Cancel" })).toHaveFocus();
  await userEvent.click(question.getByRole("button", { name: "Delete" }));

  expect(await screen.findByText("Sam Sample was deleted.")).toBeVisible();
  expect(program.changes).toEqual([{ change: null, revision: '"3"' }]);
  expect(program.payees.map(({ name }) => name)).toEqual(["Other"]);
  expect(program.copyRemovals).toBe(0);
  expect(screen.getByText(COPIES[0] ?? "")).toBeVisible();
  await waitFor(() => {
    expect(screen.getByRole("button", { name: "Add payee" })).toHaveFocus();
  });
});

test.each([
  [0, /^Its texts are deleted too\./],
  [1, /^Its texts and 1 "always" choice are deleted too\./],
  [2, /^Its texts and 2 "always" choices are deleted too\./],
])("the question counts %i choices", async (number, expected) => {
  program.payeeDefaults = [
    ...["food", "fun"].slice(0, number).map((one) => payeeDefault("sam", one)),
    payeeDefault("other", "food"),
  ];
  const question = await askToDelete();
  expect(await question.findByText(expected)).toBeVisible();
});

test("the copies are deleted too if the user chooses that", async () => {
  const question = await askToDelete();
  await userEvent.click(
    question.getByLabelText("Also delete 2 copies of my settings"),
  );
  await userEvent.click(question.getByRole("button", { name: "Delete" }));

  expect(
    await screen.findByText(
      "Sam Sample and the copies of your settings were deleted.",
    ),
  ).toBeVisible();
  expect(program.copies).toEqual([]);
  await waitFor(() => {
    expect(screen.queryByText("Copies of your settings")).toBeNull();
  });
});

test("cancelling deletes nothing, and the choice is not remembered", async () => {
  const question = await askToDelete();
  await userEvent.click(question.getByRole("checkbox"));
  await userEvent.keyboard("{Escape}");

  await waitFor(() => {
    expect(
      screen.getByRole("button", { name: "Delete Sam Sample" }),
    ).toHaveFocus();
  });
  expect(program.changes).toEqual([]);
  await press("Delete Sam Sample");
  expect(await screen.findByRole("checkbox")).not.toBeChecked();
});

test("without copies, the question does not mention them", async () => {
  program.copies = [];
  openPage(program, "#/payees");
  await screen.findByText("Sam Sample");
  await waitFor(() => {
    expect(program.fetch).toHaveBeenCalledWith(
      "/api/v1/settings-copies",
      undefined,
    );
  });
  await press("Delete Sam Sample");
  const question = within(await screen.findByRole("alertdialog"));
  await waitFor(() => {
    expect(question.queryByText(/Copies of your settings/)).toBeNull();
  });
  expect(question.queryByRole("checkbox")).toBeNull();
});

test("a payee that was not deleted keeps the copies too", async () => {
  const question = await askToDelete();
  await userEvent.click(question.getByRole("checkbox"));
  program.onChange = () => Promise.resolve(refuse(412, "OLD_REVISION"));
  await userEvent.click(question.getByRole("button", { name: "Delete" }));

  expect(
    await screen.findByText(/payee was not deleted, because .* another tab/),
  ).toBeVisible();
  expect(program.copyRemovals).toBe(0);
  expect(program.payees).toHaveLength(2);
});

test("says that a confirmed row still has the payee", async () => {
  const question = await askToDelete();
  program.onChange = () =>
    Promise.resolve(refuse(409, "CONFIRMED_ROWS_USE_IT"));
  await userEvent.click(question.getByRole("button", { name: "Delete" }));

  expect(
    await screen.findByText(/a row that you confirmed has it.*page Review/),
  ).toBeVisible();
  expect(program.payees).toHaveLength(2);
});

test.each([
  [["Snacks"], 'because the rule "Snacks" uses it.'],
  [["Snacks", "Gas"], 'because the rules "Snacks" and "Gas" use it.'],
])("names the rules %j that use the payee", async (rule_names, why) => {
  const question = await askToDelete();
  program.onChange = () =>
    Promise.resolve(refuse(409, "PAYEE_USED_BY_RULE", { rule_names }));
  await userEvent.click(question.getByRole("button", { name: "Delete" }));

  expect(
    await screen.findByText(
      `The payee was not deleted, ${why} Change or delete that first, or switch the payee off instead.`,
    ),
  ).toBeVisible();
  expect(program.payees).toHaveLength(2);
});

test("a copy that is in use is named, and deleting it can be tried again", async () => {
  program.copiesInUse = COPIES.slice(1);
  const question = await askToDelete();
  await userEvent.click(question.getByRole("checkbox"));
  await userEvent.click(question.getByRole("button", { name: "Delete" }));

  expect(
    await screen.findByText(
      "1 copy could not be deleted, because another program is using it. Close that program and try again.",
    ),
  ).toBeVisible();
  expect(screen.getByText(COPIES[1] ?? "")).toBeVisible();
  expect(screen.queryByText(COPIES[0] ?? "")).toBeNull();
  expect(screen.queryByText("Sam Sample")).toBeNull();

  await press("Try again");
  await waitFor(() => {
    expect(program.copyRemovals).toBe(2);
  });
  expect(await screen.findByText(/^1 copy could not be deleted/)).toBeVisible();
  expect(
    screen.queryByText("The copies of your settings were deleted."),
  ).toBeNull();
  program.copiesInUse = [];
  await press("Try again");
  expect(
    await screen.findByText("The copies of your settings were deleted."),
  ).toBeVisible();
  expect(screen.queryByText("Copies of your settings")).toBeNull();
  expect(screen.getByRole("button", { name: "Add payee" })).toHaveFocus();
});

test("copies that are left can be deleted after a reload, after a question", async () => {
  program.payees = [];
  openPage(program, "#/payees");
  await press("Delete copies");

  const question = within(await screen.findByRole("alertdialog"));
  expect(question.getByText(NO_WAY_BACK)).toBeVisible();
  expect(program.copyRemovals).toBe(0);
  await userEvent.click(question.getByRole("button", { name: "Delete" }));
  await waitFor(() => {
    expect(program.copies).toEqual([]);
  });
});

test("says if the program did not answer about the copies", async () => {
  const question = await askToDelete();
  await userEvent.click(question.getByRole("checkbox"));
  program.onDeleteCopies = () => Promise.reject(new TypeError("Failed"));
  await userEvent.click(question.getByRole("button", { name: "Delete" }));

  expect(
    await screen.findByText(/^Sam Sample was deleted, but not the copies/),
  ).toBeVisible();
  expect(
    screen.getByText(/copies were not deleted, because the program does not/),
  ).toBeVisible();
});
