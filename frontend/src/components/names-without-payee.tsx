import { useEffect, useId, useRef, useState } from "react";

import { Field } from "@/components/field";
import { Button } from "@/components/ui/button";
import type { Names, NameWithoutPayee, Payee } from "@/lib/api";
import { searchPayees, useSwitchOn } from "@/lib/payees";
import { whyNotDone } from "@/lib/problems";
import { count } from "@/lib/session";

/** So many names are shown at first. Otherwise the payees would be far down the page. */
const NAMES_AT_FIRST = 10;

/** So many payees are offered for a name. A search finds the others. */
const PAYEES_OFFERED = 8;

interface NamesWithoutPayeeProps {
  names: Names;
  payees: Payee[];
  /** While another form is open. */
  isBusy: boolean;
  /** The name for which an existing payee is being searched. */
  searchedFor: NameWithoutPayee | null;
  onNew: (found: NameWithoutPayee, button: HTMLElement) => void;
  onNewCash: (button: HTMLElement) => void;
  onSearch: (found: NameWithoutPayee, button: HTMLElement) => void;
  onChosen: (payee: Payee, found: NameWithoutPayee) => void;
  onCancel: () => void;
}

/** The names in the open files that no payee has, each with the ways to give it one. */
export function NamesWithoutPayee({
  names: { names, names_not_shown, reasons, files_not_counted },
  payees,
  isBusy,
  searchedFor,
  onNew,
  onNewCash,
  onSearch,
  onChosen,
  onCancel,
}: NamesWithoutPayeeProps) {
  const titleId = useId();
  const [showsAll, setShowsAll] = useState(false);
  const firstMore = useRef<HTMLButtonElement>(null);
  const shown = showsAll ? names : names.slice(0, NAMES_AT_FIRST);
  const button = {
    variant: "outline",
    size: "sm",
    disabled: isBusy,
    focusableWhenDisabled: true,
  } as const;

  useEffect(() => {
    if (showsAll) firstMore.current?.focus(); // the button "Show more" is gone
  }, [showsAll]);

  const cashRows = (reason: string) =>
    reasons.find((one) => one.reason === reason)?.rows ?? 0;

  return (
    <section aria-labelledby={titleId} className="flex flex-col gap-3">
      <h2 id={titleId} className="text-xl font-semibold">
        Names without a payee
      </h2>
      <CashNotice
        withoutPayee={cashRows("no_cash_payee")}
        withSeveral={cashRows("several_cash_payees")}
        payees={payees}
        isBusy={isBusy}
        onNew={onNewCash}
      />
      {names.length === 0 && <p>There are no names without a payee.</p>}
      {names.length > 0 && (
        <ul
          aria-labelledby={titleId}
          className="flex flex-col divide-y rounded-lg border bg-card"
        >
          {shown.map((found, index) => (
            <li key={found.name} className="flex flex-col gap-3 p-4">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="min-w-0 text-sm break-words">
                  <p className="font-medium">{found.name}</p>
                  <p className="text-muted-foreground">
                    {[
                      count(found.rows, "row"),
                      ...found.institutions.map(
                        (one) => one ?? "Account without a bank name",
                      ),
                    ].join(" · ")}
                  </p>
                  {found.possible_transfers > 0 && (
                    <p>{describeTransfers(found.possible_transfers)}</p>
                  )}
                </div>
                <span className="flex flex-wrap gap-2">
                  <Button
                    {...button}
                    ref={index === NAMES_AT_FIRST ? firstMore : null}
                    aria-label={`New payee for ${found.name}`}
                    onClick={(event) => {
                      onNew(found, event.currentTarget);
                    }}
                  >
                    New payee
                  </Button>
                  {payees.length > 0 && (
                    <Button
                      {...button}
                      aria-label={`Add to an existing payee: ${found.name}`}
                      onClick={(event) => {
                        onSearch(found, event.currentTarget);
                      }}
                    >
                      Add to an existing payee
                    </Button>
                  )}
                </span>
              </div>
              {searchedFor?.name === found.name && (
                <PayeeSearch
                  found={searchedFor}
                  payees={payees}
                  onChosen={onChosen}
                  onCancel={onCancel}
                />
              )}
            </li>
          ))}
        </ul>
      )}
      {names.length > shown.length && (
        <Button
          variant="outline"
          className="self-start"
          onClick={() => {
            setShowsAll(true);
          }}
        >
          Show {count(names.length - shown.length, "more name")}
        </Button>
      )}
      {names_not_shown > 0 && (
        <p className="text-sm">
          {count(names_not_shown, "more name")} not listed. They appear when the
          names above have a payee.
        </p>
      )}
      {files_not_counted > 0 && (
        <p className="text-sm">
          {count(files_not_counted, "open file")} not counted, because the
          account or the bank layout is missing.
        </p>
      )}
    </section>
  );
}

/** The conditions of Export Design, section 4: both accounts are here, with one currency. */
function describeTransfers(rows: number): string {
  return rows === 1
    ? "1 row could be a transfer. It needs no payee if both accounts are in this program and have the same currency."
    : `${rows.toLocaleString("en")} rows could be transfers. They need no payee if both accounts are in this program and have the same currency.`;
}

/** Finds the payee that should get a name. The first ones are offered at once. */
function PayeeSearch({
  found,
  payees,
  onChosen,
  onCancel,
}: {
  found: NameWithoutPayee;
  payees: Payee[];
  onChosen: (payee: Payee, found: NameWithoutPayee) => void;
  onCancel: () => void;
}) {
  const [search, setSearch] = useState("");
  const input = useRef<HTMLInputElement>(null);
  useEffect(() => {
    input.current?.focus();
  }, []);

  const fitting = searchPayees(payees, search);
  const offered = fitting.slice(0, PAYEES_OFFERED);
  return (
    <div
      role="group"
      aria-label={`Payee for ${found.name}`}
      className="flex flex-col gap-3"
    >
      <Field
        label="Find a payee"
        hint="Finds names and texts."
        error={undefined}
      >
        {(properties) => (
          <input
            {...properties}
            ref={input}
            type="text"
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
        {fitting.length === 0
          ? "No payee found."
          : fitting.length > offered.length &&
            `The first ${String(offered.length)} of ${fitting.length.toLocaleString("en")} payees. Type more to find another one.`}
      </p>
      <ul aria-label="Payees found" className="flex flex-col gap-2">
        {offered.map((payee) => (
          <li key={payee.id}>
            <Button
              variant="outline"
              className="h-auto min-h-11 max-w-full py-2 text-left break-words whitespace-normal"
              onClick={() => {
                onChosen(payee, found);
              }}
            >
              {payee.name}
              {!payee.is_active && " (switched off)"}
            </Button>
          </li>
        ))}
      </ul>
      <Button variant="outline" className="self-start" onClick={onCancel}>
        Cancel
      </Button>
    </div>
  );
}

/** Rows about cash find their payee by its kind. Exactly one of that kind must be in use. */
function CashNotice({
  withoutPayee,
  withSeveral,
  payees,
  isBusy,
  onNew,
}: {
  withoutPayee: number;
  withSeveral: number;
  payees: Payee[];
  isBusy: boolean;
  onNew: (button: HTMLElement) => void;
}) {
  const switchOn = useSwitchOn();
  const cash = payees.filter((payee) => payee.kind === "cash");
  const button = {
    variant: "outline",
    size: "sm",
    disabled: isBusy || switchOn.isPending,
    focusableWhenDisabled: true,
  } as const;

  if (withSeveral > 0)
    return (
      <p className="text-sm break-words">
        {count(withSeveral, "cash row")} without a payee, because several payees
        of the kind Cash are in use:{" "}
        {cash
          .filter((payee) => payee.is_active)
          .map((payee) => payee.name)
          .join(", ")}
        . Keep only one of them in use.
      </p>
    );
  if (withoutPayee === 0) return null;
  // Those that exist are switched off. Otherwise the rows would have a payee.
  return (
    <div className="flex flex-col items-start gap-2 text-sm">
      <p className="break-words">
        {count(withoutPayee, "cash row")} without a payee, because no payee of
        the kind Cash is in use.
      </p>
      <div className="flex flex-wrap gap-2">
        {cash.map((payee) => (
          <Button
            {...button}
            key={payee.id}
            onClick={() => {
              switchOn.mutate(payee);
            }}
          >
            Switch on {payee.name}
          </Button>
        ))}
        <Button
          {...button}
          onClick={(event) => {
            onNew(event.currentTarget);
          }}
        >
          New payee for cash
        </Button>
      </div>
      <p role="alert" className="text-error">
        {switchOn.error &&
          whyNotDone(switchOn.error, "The payee was not switched on")}
      </p>
    </div>
  );
}
