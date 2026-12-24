import { useEffect, useRef, useState } from "react";

import { DeletePayee } from "@/components/delete-payee";
import {
  ChoiceForm,
  ChoiceList,
  DeletedChoices,
} from "@/components/payee-choices";
import {
  useBringBack,
  useChangeChoice,
  useDeleteChoice,
  usePayeeDefaults,
  whatIsReadyAgain,
  whatSwitchingDid,
  whatWentBack,
  whyNotBroughtBack,
  type DeletedChoice,
} from "@/lib/payee-defaults";
import { Field } from "@/components/field";
import { NamesWithoutPayee } from "@/components/names-without-payee";
import { PayeeForm, TextForm } from "@/components/payee-form";
import { SettingsCopies } from "@/components/settings-copies";
import { Button } from "@/components/ui/button";
import { useAccounts } from "@/lib/accounts";
import type {
  Account,
  Names,
  NameWithoutPayee,
  Payee,
  PayeeDefault,
  PayeeText,
} from "@/lib/api";
import {
  banksOf,
  describeText,
  KIND_NAMES,
  searchPayees,
  useCopies,
  useDeleteCopies,
  useDeletePayee,
  useNamesWithoutPayee,
  usePayees,
  useRemoveText,
} from "@/lib/payees";
import { whyNotDone } from "@/lib/problems";
import { pathOf, useCategories, useNewestCategories } from "@/lib/categories";
import { useSession } from "@/lib/session";

/** What is open. `found` is the name in the open files for which it was opened. */
type OpenForm =
  | { what: "new"; found?: NameWithoutPayee; isCash?: boolean }
  | { what: "payee"; payee: Payee }
  | { what: "text"; payee: Payee; text?: PayeeText; found?: NameWithoutPayee }
  | { what: "choice"; payee: Payee; choice: PayeeDefault }
  | { what: "search"; found: NameWithoutPayee };

/**
 * The lists as they were when the form was opened. They stand still behind it: if another tab
 * deletes the payee, the form stays with what was typed, and can say so.
 */
interface Lists {
  payees: Payee[] | undefined;
  names: Names | undefined;
  defaults: PayeeDefault[];
}

/**
 * Lists the payees with their texts and "always" choices, and the names that need one. Adds, changes and deletes them.
 * One form is open at a time.
 */
export function PayeesPage() {
  const { data: currentPayees, isError } = usePayees();
  const { data: accounts = [] } = useAccounts();
  const { data: categories = [] } = useCategories();
  const newestCategories = useNewestCategories();
  const { data: session } = useSession();
  const { data: currentNames, isError: noNames } = useNamesWithoutPayee(
    (session?.files.length ?? 0) > 0,
  );
  const { data: copies } = useCopies();
  const { data: currentDefaults = [] } = usePayeeDefaults();
  const remove = useRemoveText();
  const changeChoice = useChangeChoice();
  const removeChoice = useDeleteChoice();
  const bringBack = useBringBack();
  // Several can wait here. Leaving or reloading the page ends the offers.
  const [deleted, setDeleted] = useState<DeletedChoice[]>([]);
  const removePayee = useDeletePayee();
  const removeCopies = useDeleteCopies();
  const [deleting, setDeleting] = useState<Payee | null>(null);
  const [open, setOpen] = useState<OpenForm | null>(null);
  const [lists, setLists] = useState<Lists | null>(null);
  const [message, setMessage] = useState("");
  const [search, setSearch] = useState("");
  const opener = useRef<HTMLElement>(null);
  const addButton = useRef<HTMLButtonElement>(null);
  const { payees, names, defaults } = lists ?? {
    payees: currentPayees,
    names: currentNames,
    defaults: currentDefaults,
  };
  const banks = banksOf(accounts);
  const changes = [remove, removePayee, changeChoice, removeChoice, bringBack];
  const isBusy = open !== null || changes.some((one) => one.isPending);
  const openPayee = open && "payee" in open ? open.payee : null;

  useEffect(() => {
    if (open !== null || opener.current === null) return;
    // The lists are current again. Do not leave keyboard users at the top if the button is gone.
    (opener.current.isConnected ? opener : addButton).current?.focus();
    opener.current = null;
  }, [open]);

  /** Takes away what was said about the change before. */
  function startAgain() {
    setMessage("");
    for (const one of changes) one.reset();
  }

  function openForm(what: OpenForm, button: HTMLElement) {
    opener.current = button;
    startAgain();
    setLists({
      payees: currentPayees,
      names: currentNames,
      defaults: currentDefaults,
    });
    setOpen(what);
  }

  function close() {
    setOpen(null);
    setLists(null);
  }

  const form = {
    onCancel: close,
    onSaved: (saved: string) => {
      // A new payee must not be hidden by the search.
      if (open?.what === "new") setSearch("");
      close();
      setMessage(saved);
    },
  };

  function removeText(payee: Payee, text: PayeeText) {
    startAgain();
    remove.mutate(
      { payee, text },
      {
        onSuccess: () => {
          setMessage(`The text of ${payee.name} was removed.`);
          // Its button is gone. Do not leave keyboard users at the top.
          document.getElementById(addTextId(payee))?.focus();
        },
      },
    );
  }

  function switchChoice(payee: Payee, choice: PayeeDefault) {
    startAgain();
    const is_active = !choice.is_active;
    changeChoice.mutate(
      { choice, change: { is_active } },
      {
        onSuccess: (switched) => {
          setMessage(
            `The choice for ${payee.name} was switched ${is_active ? "on" : "off"}. ${whatSwitchingDid(switched, newestCategories())}`,
          );
        },
      },
    );
  }

  function deleteChoice(payee: Payee, choice: PayeeDefault) {
    startAgain();
    removeChoice.mutate(choice, {
      onSuccess: ({ rows_back_to_review: rowsBackToReview }) => {
        setDeleted((others) => [...others, { choice, rowsBackToReview }]);
        setMessage(
          `The choice for ${payee.name} was deleted. ${whatWentBack(rowsBackToReview)}`,
        );
        document.getElementById(addTextId(payee))?.focus(); // its button is gone
      },
    });
  }

  function bringBackChoice(payee: Payee, choice: PayeeDefault) {
    startAgain();
    bringBack.mutate(choice.id, {
      onSuccess: ({ became_ready }) => {
        setDeleted((all) => all.filter((one) => one.choice.id !== choice.id));
        setMessage(
          `The choice for ${payee.name} is back as it was.${whatIsReadyAgain(became_ready)}`,
        );
        document.getElementById(addTextId(payee))?.focus(); // its button is gone
      },
    });
  }

  async function deletePayee(payee: Payee, withCopies: boolean) {
    setDeleting(null);
    startAgain();
    try {
      await removePayee.mutateAsync(payee);
    } catch {
      return; // The page says why. The copies stay.
    }
    setMessage(`${payee.name} was deleted.`);
    addButton.current?.focus();
    if (!withCopies) return;
    try {
      const left = await removeCopies.mutateAsync();
      setMessage(
        left.names.length === 0
          ? `${payee.name} and the copies of your settings were deleted.`
          : `${payee.name} was deleted, but not all copies of your settings. The end of this page says what to do.`,
      );
    } catch {
      setMessage(
        `${payee.name} was deleted, but not the copies of your settings. The end of this page says why.`,
      );
    }
  }

  const found = new Set(searchPayees(payees ?? [], search).map(({ id }) => id));
  // The payee whose form is open stays, so that a search never discards what was typed.
  const shown = (payees ?? []).filter(
    ({ id }) => found.has(id) || id === openPayee?.id,
  );
  const inOrder = [
    ...shown.filter((payee) => payee.is_active),
    ...shown.filter((payee) => !payee.is_active),
  ];

  return (
    <>
      <p className="text-muted-foreground">
        Payees are the stores, people and services in your bank files. Each has
        texts by which the program recognizes it.
      </p>
      <div className="flex flex-wrap items-center gap-4">
        <Button
          ref={addButton}
          disabled={isBusy}
          focusableWhenDisabled
          onClick={(event) => {
            openForm({ what: "new" }, event.currentTarget);
          }}
        >
          Add payee
        </Button>
        <p role="status" className="min-w-0 text-sm break-words">
          {message}
        </p>
      </div>
      {[
        { error: remove.error, what: "The text was not removed" },
        { error: removePayee.error, what: "The payee was not deleted" },
        { error: changeChoice.error, what: "The choice was not changed" },
        { error: removeChoice.error, what: "The choice was not deleted" },
      ].map(
        ({ error, what }) =>
          error && (
            <p
              key={what}
              role="alert"
              className="text-sm font-medium text-error"
            >
              {whyNotDone(error, what)}
            </p>
          ),
      )}
      {bringBack.error && (
        <p role="alert" className="text-sm font-medium text-error">
          {whyNotBroughtBack(bringBack.error)}
        </p>
      )}
      {open?.what === "new" && (
        <PayeeForm
          {...(open.found && { found: open.found })}
          {...(open.isCash && { isCash: true })}
          {...form}
        />
      )}
      {!names && noNames && (
        <p role="alert">The names in the open files cannot be shown.</p>
      )}
      {names && payees && (
        <NamesWithoutPayee
          names={names}
          payees={payees}
          isBusy={isBusy}
          searchedFor={open?.what === "search" ? open.found : null}
          onNew={(name, button) => {
            openForm({ what: "new", found: name }, button);
          }}
          onNewCash={(button) => {
            openForm({ what: "new", isCash: true }, button);
          }}
          onSearch={(name, button) => {
            openForm({ what: "search", found: name }, button);
          }}
          onChosen={(payee, name) => {
            // Cancel goes back to the button of the name.
            setOpen({ what: "text", payee, found: name });
          }}
          onCancel={close}
        />
      )}
      {names && payees && payees.length > 0 && (
        <h2 className="text-xl font-semibold">Your payees</h2>
      )}
      {!payees && isError && (
        <p role="alert">
          The payees cannot be shown. The program may have stopped.
        </p>
      )}
      {payees?.length === 0 && open === null && <p>No payees yet.</p>}
      {payees && payees.length > 0 && (
        <>
          <Field label="Search" hint="Finds names and texts." error={undefined}>
            {(input) => (
              <input
                {...input}
                type="search"
                autoComplete="off"
                maxLength={200}
                value={search}
                onChange={(event) => {
                  setSearch(event.currentTarget.value);
                }}
              />
            )}
          </Field>
          <p role="status" className="text-sm">
            {search.trim() !== "" &&
              `${found.size.toLocaleString("en")} of ${payees.length.toLocaleString("en")} payees found.`}
          </p>
          <ul aria-label="Payees" className="flex flex-col gap-3">
            {inOrder.map((payee) => (
              <li key={payee.id} className="flex flex-col gap-3">
                <PayeeCard
                  payee={payee}
                  categories={categories
                    .filter((one) => payee.category_ids.includes(one.id))
                    .map((one) => pathOf(categories, one))}
                  banks={banks}
                  choices={defaults.filter((one) => one.payee_id === payee.id)}
                  deleted={deleted.filter(
                    (one) => one.choice.payee_id === payee.id,
                  )}
                  accounts={accounts}
                  isBusy={isBusy}
                  onOpen={openForm}
                  onDelete={() => {
                    setDeleting(payee);
                  }}
                  onRemove={(text) => {
                    removeText(payee, text);
                  }}
                  onSwitchChoice={(choice) => {
                    switchChoice(payee, choice);
                  }}
                  onDeleteChoice={(choice) => {
                    deleteChoice(payee, choice);
                  }}
                  onBringBack={(choice) => {
                    bringBackChoice(payee, choice);
                  }}
                />
                {open?.what === "choice" && open.payee.id === payee.id && (
                  <ChoiceForm
                    payee={open.payee}
                    choice={open.choice}
                    accounts={accounts}
                    {...form}
                  />
                )}
                {open?.what === "payee" && open.payee.id === payee.id && (
                  <PayeeForm payee={open.payee} {...form} />
                )}
                {open?.what === "text" && open.payee.id === payee.id && (
                  <TextForm
                    payee={open.payee}
                    {...(open.text && { text: open.text })}
                    {...(open.found && { found: open.found })}
                    onSwitchedOn={(changed) => {
                      setOpen({ ...open, payee: changed });
                      setLists({
                        names,
                        defaults,
                        payees: payees.map((one) =>
                          one.id === changed.id ? changed : one,
                        ),
                      });
                    }}
                    {...form}
                  />
                )}
              </li>
            ))}
          </ul>
        </>
      )}
      {copies && copies.names.length > 0 && (
        <SettingsCopies
          names={copies.names}
          removal={removeCopies}
          onDeleted={() => {
            setMessage("The copies of your settings were deleted.");
            addButton.current?.focus();
          }}
        />
      )}
      {deleting && (
        <DeletePayee
          payee={deleting}
          choices={
            defaults.filter((one) => one.payee_id === deleting.id).length
          }
          copies={copies?.names}
          onConfirm={(withCopies) => {
            void deletePayee(deleting, withCopies);
          }}
          onCancel={() => {
            setDeleting(null);
          }}
        />
      )}
    </>
  );
}

interface PayeeCardProps {
  payee: Payee;
  /** The names of its possible categories. */
  categories: string[];
  banks: Map<string, string>;
  choices: PayeeDefault[];
  deleted: DeletedChoice[];
  accounts: Account[];
  isBusy: boolean;
  onOpen: (form: OpenForm, button: HTMLElement) => void;
  onDelete: () => void;
  onRemove: (text: PayeeText) => void;
  onSwitchChoice: (choice: PayeeDefault) => void;
  onDeleteChoice: (choice: PayeeDefault) => void;
  onBringBack: (choice: PayeeDefault) => void;
}

function PayeeCard({
  payee,
  categories,
  banks,
  choices,
  deleted,
  accounts,
  isBusy,
  onOpen,
  onDelete,
  onRemove,
  onSwitchChoice,
  onDeleteChoice,
  onBringBack,
}: PayeeCardProps) {
  const notes = [
    KIND_NAMES[payee.kind],
    payee.ask_each_time && "Ask each time",
    !payee.is_active && "Switched off",
  ].filter(Boolean);
  const button = {
    variant: "outline",
    size: "sm",
    disabled: isBusy,
    focusableWhenDisabled: true,
  } as const;
  return (
    <div className="flex flex-col gap-3 rounded-lg border bg-card p-4">
      <div className="flex items-start justify-between gap-4">
        <div className="min-w-0 break-words">
          <p className="font-semibold">{payee.name}</p>
          <p className="text-sm text-muted-foreground">{notes.join(" · ")}</p>
          {categories.length > 0 && (
            <p className="text-sm">
              Possible categories: {categories.join(", ")}
            </p>
          )}
        </div>
        <span className="flex gap-2">
          <Button
            {...button}
            aria-label={`Change ${payee.name}`}
            onClick={(event) => {
              onOpen({ what: "payee", payee }, event.currentTarget);
            }}
          >
            Change
          </Button>
          <Button
            {...button}
            aria-label={`Delete ${payee.name}`}
            onClick={onDelete}
          >
            Delete
          </Button>
        </span>
      </div>
      {payee.aliases.length > 0 && (
        <ul
          aria-label={`Texts of ${payee.name}`}
          className="flex flex-col gap-2"
        >
          {payee.aliases.map((text) => {
            const described = describeText(text, banks);
            return (
              <li
                key={text.id}
                className="flex flex-wrap items-center justify-between gap-2 text-sm"
              >
                <span className="min-w-0 break-words">{described}</span>
                <span className="flex gap-2">
                  <Button
                    {...button}
                    aria-label={`Change text: ${described}`}
                    onClick={(event) => {
                      onOpen(
                        { what: "text", payee, text },
                        event.currentTarget,
                      );
                    }}
                  >
                    Change
                  </Button>
                  <Button
                    {...button}
                    aria-label={`Remove text: ${described}`}
                    onClick={() => {
                      onRemove(text);
                    }}
                  >
                    Remove
                  </Button>
                </span>
              </li>
            );
          })}
        </ul>
      )}
      <Button
        {...button}
        id={addTextId(payee)}
        className="self-start"
        aria-label={`Add text to ${payee.name}`}
        onClick={(event) => {
          onOpen({ what: "text", payee }, event.currentTarget);
        }}
      >
        Add text
      </Button>
      {choices.length > 0 && (
        <ChoiceList
          payee={payee}
          choices={choices}
          accounts={accounts}
          isBusy={isBusy}
          onOpen={(choice, button) => {
            onOpen({ what: "choice", payee, choice }, button);
          }}
          onSwitch={onSwitchChoice}
          onDelete={onDeleteChoice}
        />
      )}
      {deleted.length > 0 && (
        <DeletedChoices
          payee={payee}
          deleted={deleted}
          accounts={accounts}
          isBusy={isBusy}
          onBringBack={onBringBack}
        />
      )}
    </div>
  );
}

function addTextId(payee: Payee): string {
  return `add-text-${payee.id}`;
}
