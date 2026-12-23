import { useRef, useState } from "react";

import { Field } from "@/components/field";
import { PayeeForm, TextForm } from "@/components/payee-form";
import { Button } from "@/components/ui/button";
import { useAccounts } from "@/lib/accounts";
import type { Payee, PayeeText } from "@/lib/api";
import {
  banksOf,
  describeText,
  KIND_NAMES,
  searchPayees,
  usePayees,
  useRemoveText,
  whyNotRemoved,
} from "@/lib/payees";

/** The form that is open. Without a payee, it is for a new one. */
type OpenForm =
  | { what: "payee"; payee?: Payee }
  | { what: "text"; payee: Payee; text?: PayeeText };

/** Lists the payees with their texts, and adds and changes both. One form is open at a time. */
export function PayeesPage() {
  const { data: payees, isError } = usePayees();
  const { data: accounts = [] } = useAccounts();
  const remove = useRemoveText();
  const [open, setOpen] = useState<OpenForm | null>(null);
  const [message, setMessage] = useState("");
  const [search, setSearch] = useState("");
  const opener = useRef<HTMLElement>(null);
  const banks = banksOf(accounts);
  const isBusy = open !== null || remove.isPending;

  function openForm(what: OpenForm, button: HTMLElement) {
    opener.current = button;
    setMessage("");
    remove.reset();
    setOpen(what);
  }

  function close() {
    setOpen(null);
    opener.current?.focus();
  }

  const form = {
    onCancel: close,
    onSaved: (saved: string) => {
      // A new payee must not be hidden by the search.
      if (open?.what === "payee" && !open.payee) setSearch("");
      close();
      setMessage(saved);
    },
  };

  function removeText(payee: Payee, text: PayeeText) {
    setMessage("");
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

  const found = new Set(searchPayees(payees ?? [], search).map(({ id }) => id));
  // The payee whose form is open stays, so that a search never discards what was typed.
  const shown = (payees ?? []).filter(
    ({ id }) => found.has(id) || id === open?.payee?.id,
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
          disabled={isBusy}
          focusableWhenDisabled
          onClick={(event) => {
            openForm({ what: "payee" }, event.currentTarget);
          }}
        >
          Add payee
        </Button>
        <p role="status" className="min-w-0 text-sm break-words">
          {message}
        </p>
      </div>
      {remove.error && (
        <p role="alert" className="text-sm font-medium text-error">
          {whyNotRemoved(remove.error)}
        </p>
      )}
      {open?.what === "payee" && !open.payee && <PayeeForm {...form} />}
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
                  banks={banks}
                  isBusy={isBusy}
                  onOpen={openForm}
                  onRemove={(text) => {
                    removeText(payee, text);
                  }}
                />
                {open?.what === "payee" && open.payee?.id === payee.id && (
                  <PayeeForm payee={open.payee} {...form} />
                )}
                {open?.what === "text" && open.payee.id === payee.id && (
                  <TextForm
                    payee={open.payee}
                    {...(open.text && { text: open.text })}
                    {...form}
                  />
                )}
              </li>
            ))}
          </ul>
        </>
      )}
    </>
  );
}

interface PayeeCardProps {
  payee: Payee;
  banks: Map<string, string>;
  isBusy: boolean;
  onOpen: (form: OpenForm, button: HTMLElement) => void;
  onRemove: (text: PayeeText) => void;
}

function PayeeCard({ payee, banks, isBusy, onOpen, onRemove }: PayeeCardProps) {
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
        </div>
        <Button
          {...button}
          aria-label={`Change ${payee.name}`}
          onClick={(event) => {
            onOpen({ what: "payee", payee }, event.currentTarget);
          }}
        >
          Change
        </Button>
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
    </div>
  );
}

function addTextId(payee: Payee): string {
  return `add-text-${payee.id}`;
}
