import { QueryClientProvider } from "@tanstack/react-query";
import { render, screen, within } from "@testing-library/react";
import { vi } from "vitest";

import { App } from "@/app";
import type {
  Account,
  BankCategories,
  DateForAccounts,
  ExportCheck,
  ExportToCheck,
  PayeeDefault,
  PayeeDefaultChange,
  RowChanges,
  BankRename,
  Category,
  CategoryName,
  Learned,
  LeftOut,
  PayeeToApprove,
  Proposal,
  Proposals,
  Replay,
  NameToChoose,
  Decision,
  FileRows,
  History,
  HistoryDraft,
  HistoryLayout,
  HistoryPreview,
  Names,
  Layout,
  LayoutDraft,
  NewAccount,
  NewCategory,
  NewPayee,
  NewText,
  OpenBankCategories,
  OpenFile,
  Payee,
  Preferences,
  Preview,
  ReviewRow,
  RowWithPayee,
  RowsToFind,
  Session,
  StarterCategory,
  TargetDefinition,
  TargetPreview,
  TextToTry,
  TransferToSettle,
  Trial,
  UndoneChoice,
  Rule,
} from "@/lib/api";
import { createQueryClient } from "@/lib/query-client";

/** Plays the program for the page. Its answers follow the API Specification. */
/** An "always" choice for money out, for all accounts. */
export function payeeDefault(
  payee_id: string,
  category_id: string,
): PayeeDefault {
  return {
    id: `${payee_id}-${category_id}`,
    payee_id,
    direction: "money_out",
    account_id: null,
    type: "expense",
    category_id,
    layout_type: "expense",
    is_active: true,
    created_on: "2026-12-15",
    payee_revision: 1,
    suitable_types: {
      expense: ["expense", "fee", "refund"],
      income: [],
      transfer: ["transfer_candidate"],
      neutral: ["expense", "transfer_candidate"],
    },
  };
}

export class FakeProgram {
  saved: Preferences = {
    theme: "harbor",
    color_mode: "system",
    preferred_target: null,
    revision: 1,
  };
  /** Every change that the page sent, in this order. */
  changes: { change: unknown; revision: string | null }[] = [];
  quits: RequestInit[] = [];
  /** Every change of an open file that the page sent, in this order. */
  fileChanges: unknown[] = [];
  accounts: Account[] = [];
  payees: Payee[] = [];
  categories: Category[] = [];
  /** The user's "always" choices. */
  payeeDefaults: PayeeDefault[] = [];
  rules: Rule[] = [];
  /** The deleted ones, and what each change of a choice does to the open rows. */
  deletedChoices: PayeeDefault[] = [];
  refundsBack = 0;
  rowChanges: RowChanges = {
    rows_back_to_review: 0,
    became_ready: 0,
    back_because: [],
  };
  /** What the user said about transfers, and the rows afterwards. */
  settled: { settling: TransferToSettle; revision: string | null }[] = [];
  afterSettling: ReviewRow[] | null = null;
  onSettle: ((settling: TransferToSettle) => Response | undefined) | null =
    null;
  /** Answers the change of a choice instead of the program. */
  onChangeChoice: (() => Response) | null = null;
  /** The user's categories for those of the banks, and what the open files contain. */
  bankCategories: BankCategories = { revision: 1, mappings: [] };
  openBankCategories: OpenBankCategories = {
    found: [],
    not_shown: 0,
    files_not_counted: 0,
  };
  starter: StarterCategory[] = [];
  /** The names in the open files. Those that a payee has are left out, as in the program. */
  names: Names = {
    names: [],
    names_not_shown: 0,
    reasons: [],
    files_not_counted: 0,
  };
  /** The copies of the settings, and those of them that another program is using. */
  copies: string[] = [];
  copiesInUse: string[] = [];
  copyRemovals = 0;
  /** Replaces the normal answer to deleting the copies. */
  onDeleteCopies: (() => Promise<Response>) | null = null;
  /** Every text that the page tried, in this order. */
  tried: TextToTry[] = [];
  /** What the program says about a tried text. */
  onTry: (text: TextToTry) => Promise<Response> = () =>
    Promise.resolve(Response.json(NO_ROWS));
  /** Every bank name that the page tried, and what it means for the texts. */
  banksTried: string[] = [];
  onTryBank: () => Promise<Response> = () =>
    Promise.resolve(Response.json(this.rename));
  rename: BankRename = NO_TEXTS;
  session: Session = {
    revision: 1,
    files: [],
    accounts: [],
    rows: {
      undecided: 0,
      decided: 0,
      not_saved: [],
      changed_after_saving: [],
      in_several_files: 0,
      left_out_after_saving: [],
      unknown_after_saving: [],
    },
    history_name: null,
  };
  /** What the program finds in every export of a budget that the page opens. */
  history: History = exampleHistory();
  replay: Replay = {
    revision: 1,
    months: [],
    not_compared: [],
    files_not_counted: 0,
    wrong_payees: [],
    wrong_payees_not_shown: 0,
    wrong_rules: [],
  };
  targets: ExampleTarget[] = exampleTargets();
  /** The keys of those that are switched off. */
  targetsOff: string[] = [];
  /** The keys of those that break a newer rule. */
  brokenTargets: string[] = [];
  /** It grows with every change of an own one. */
  targetRevision = 1;
  /** Every switch of a profile that the page sent, in this order. */
  targetChanges: { key: string; change: unknown; revision: string | null }[] =
    [];
  /** Every profile that the page saved, in this order. */
  savedDefinitions: {
    definition: TargetDefinition;
    revision: string | null;
  }[] = [];
  /** Refuses the next profile with this code. */
  refuseTarget: [number, string] | null = null;
  /** What the preview of a draft shows. */
  onTargetPreview: (draft: TargetDefinition) => TargetPreview = () => ({
    problems: [],
    text: "first line\r\nsecond line\r\n",
  });
  /** Every draft that the page tried, in this order. */
  targetDrafts: TargetDefinition[] = [];
  /** What an export would write. It can depend on what the page asks for. */
  onExport: (
    wanted: ExportToCheck,
  ) => ExportCheck | Response | Promise<ExportCheck> = () => exportCheck();
  /** Every export that the page asked about, in this order. */
  exports: ExportToCheck[] = [];
  /** The answer to saving the file. */
  onSave: () => Response | Promise<Response> = () => exportedFile();
  /** Every file that the page asked for, with the revision that it was based on. */
  saves: {
    wanted: ExportToCheck & { target_revision?: number | null };
    revision: string | null;
  }[] = [];
  /** How often the page asked for the replay. */
  replays = 0;
  proposals: Proposals = {
    revision: 0,
    payees: [],
    payees_not_shown: 0,
    names_not_used: [],
    names_not_used_not_shown: 0,
    cash_rows: 0,
    cash_payee_missing: false,
    category_names_not_decided: 0,
    files_not_counted: 0,
    renamed: [],
  };
  readonly approvals: {
    payees: PayeeToApprove[];
    left_out: LeftOut[];
    revision: string | null;
  }[] = [];
  onApprove: (() => Response) | null = null;
  /** What is still proposed for a payee after it was saved. */
  stays: Proposal[] = [];
  /** What saving did to the open rows. */
  learned: Partial<Learned> = {};
  /** The category names of the open export. */
  categoryNames: CategoryName[] = [];
  namesNotShown = 0;
  /** Every list of choices for them that the page sent, in this order. */
  nameChoices: { choices: NameToChoose[]; revision: string | null }[] = [];
  /** Answers the choices instead of the program. */
  onChooseNames: (() => Response) | null = null;
  /** Replaces the normal answer to opening an export. */
  onOpenHistory: (() => Response) | null = null;
  /** What the program reads in every file, once it has an account. */
  reading: NonNullable<OpenFile["reading"]> = {
    totals: {
      currency_code: "CAD",
      transactions: 1,
      money_in: "0.00",
      money_out: "-3.50",
    },
    already_open: 0,
    undecided: 0,
    skipped: 0,
    invalid: 0,
    first_date: "2026-10-02",
    last_date: "2026-10-05",
  };
  rows: FileRows = { first_transactions: [], skipped: [], invalid: [] };
  /** The open rows of the review, and how they were before each decision. */
  review: ReviewRow[] = [];
  steps: ReviewRow[][] = [];
  /** Every filter and decision that the page sent, in this order. */
  searches: RowsToFind[] = [];
  decisions: { decision: Decision; revision: string | null }[] = [];
  /** What undoing finds still saved, and the revisions of the answers that took it back. */
  undoneChoice: UndoneChoice | null = null;
  choicesTakenBack: (string | null)[] = [];
  onUndoChoice: (() => Response) | null = null;
  /** Answers a decision instead of the program, for example with a refusal. */
  onDecide: ((decision: Decision) => Response | undefined) | undefined;
  becameReady = 0;
  onReadRows: (() => Promise<Response>) | null = null;
  /** What a payee gives instead of its only possible category, by its ID. */
  withPayee: Partial<Record<string, Partial<RowWithPayee>>> = {};
  /** The payees that the page asked about. Null: one that is not saved. */
  readonly triedPayees: (string | null)[] = [];
  /** The types without the choice of the payee that a row has now. */
  bankType: ReviewRow["type_with_category"] | null = null;
  onTryPayee: ((payeeId: string | null) => Promise<Response> | null) | null =
    null;
  /** The headers and bodies of the opened files. */
  uploads: { name: string | null; type: string | null; body: unknown }[] = [];
  /** Replaces the normal answer to opening a file. */
  onOpen: ((name: string) => Response | null) | null = null;
  /** Replaces the normal answer to a change or to Quit. */
  onChange: (() => Promise<Response>) | null = null;
  onQuit = (init: RequestInit) => {
    const agreed = new Headers(init.headers).get("If-Match");
    const { files, history_name } = this.session;
    if (
      (files.length > 0 || history_name !== null) &&
      agreed !== this.revision()
    )
      return Promise.resolve(
        agreed === null
          ? refuse(409, "FILES_ARE_OPEN")
          : refuse(412, "OLD_REVISION"),
      );
    return Promise.resolve(new Response(null, { status: 204 }));
  };
  /** Every draft that the page tried, in this order. */
  previews: LayoutDraft[] = [];
  /** What the program makes of a draft. */
  previewOf: (draft: LayoutDraft) => Preview = (draft) =>
    examplePreview(draft, this.fileAccount());
  /** Replaces the normal answer to a preview, for example to answer late. */
  onPreview: ((draft: LayoutDraft) => Promise<Response>) | null = null;
  /** The same for the export of a budget program. */
  historyPreviews: HistoryDraft[] = [];
  historyPreviewOf: (draft: HistoryDraft) => HistoryPreview =
    exampleHistoryPreview;
  onHistoryPreview: (() => Promise<Response>) | null = null;
  historyLayouts: HistoryLayout[] = [];
  onSaveHistoryLayout: (() => Response | null) | null = null;
  /** The layouts that the page saved. */
  layouts: Layout[] = [];
  onSaveLayout: (() => Response | null) | null = null;
  onReadSession = () => Promise.resolve(Response.json(this.session));
  onReadAccounts = () => Promise.resolve(Response.json(this.accounts));
  onReadPayees = () => Promise.resolve(Response.json(this.payees));
  onReadCategories = () => Promise.resolve(Response.json(this.categories));
  onRead = () => Promise.resolve(Response.json(this.saved));

  fetch = vi.fn<typeof fetch>(async (input, init) => {
    const path = input instanceof Request ? input.url : String(input);
    const request = `${init?.method ?? "GET"} ${path}`;
    switch (request) {
      case "GET /api/v1/preferences":
        return this.onRead();
      case "PATCH /api/v1/preferences":
        return this.change(init);
      case "GET /api/v1/accounts":
        return this.onReadAccounts();
      case "POST /api/v1/accounts":
        return this.addAccount(init);
      case "POST /api/v1/accounts/changeover-date":
        return this.setDates(init);
      case "GET /api/v1/payees":
        return this.onReadPayees();
      case "POST /api/v1/payees":
        return this.addPayee(init);
      case "GET /api/v1/categories":
        return this.onReadCategories();
      case "POST /api/v1/categories":
        return this.addCategory(init);
      case "GET /api/v1/payee-defaults":
        return Response.json(this.payeeDefaults);
      case "GET /api/v1/rules":
        return Response.json(this.rules);
      case "GET /api/v1/bank-category-mappings":
        return Response.json(this.bankCategories);
      case "PUT /api/v1/bank-category-mappings":
        return this.saveBankCategories(init);
      case "GET /api/v1/session/bank-categories":
        return Response.json(this.openBankCategories);
      case "GET /api/v1/starter-categories":
        return Response.json(this.starter);
      case "POST /api/v1/starter-categories":
        return this.addStarter(init);
      case "GET /api/v1/settings-copies":
        return Response.json({ names: this.copies });
      case "DELETE /api/v1/settings-copies": {
        const refused = this.refused(new Headers(init?.headers));
        if (refused) return refused;
        this.copyRemovals += 1;
        if (this.onDeleteCopies) return this.onDeleteCopies();
        this.copies = this.copiesInUse;
        return Response.json({ names: this.copies });
      }
      case "GET /api/v1/session/names-without-payee":
        return Response.json({
          ...this.names,
          names: this.names.names.filter(({ name }) => !this.hasPayee(name)),
        });
      case "POST /api/v1/session/try-text": {
        const text = JSON.parse(init?.body as string) as TextToTry;
        this.tried.push(text);
        return this.refused(new Headers(init?.headers)) ?? this.onTry(text);
      }
      case "POST /api/v1/quit":
        this.quits.push(init ?? {});
        return this.onQuit(init ?? {});
      case "GET /api/v1/session":
        return this.onReadSession();
      case "POST /api/v1/session/rows":
        return this.findRows(init);
      case "POST /api/v1/session/try-payee":
        return this.tryPayee(init);
      case "GET /api/v1/target-profiles":
        return Response.json(this.savedTargets());
      case "POST /api/v1/target-profiles":
        return this.saveTarget(init);
      case "POST /api/v1/target-profiles/preview": {
        const { definition } = JSON.parse(init?.body as string) as {
          definition: TargetDefinition;
        };
        this.targetDrafts.push(definition);
        return (
          this.refused(new Headers(init?.headers)) ??
          Response.json(this.onTargetPreview(definition))
        );
      }
      case "POST /api/v1/session/export-preview": {
        const wanted = JSON.parse(init?.body as string) as ExportToCheck;
        this.exports.push(wanted);
        const answer = await this.onExport(wanted);
        return answer instanceof Response ? answer : Response.json(answer);
      }
      case "POST /api/v1/session/export":
        this.saves.push({
          wanted: JSON.parse(init?.body as string) as ExportToCheck,
          revision: new Headers(init?.headers).get("If-Match"),
        });
        return this.onSave();
      case "POST /api/v1/session/decisions":
        return this.decide(init);
      case "POST /api/v1/session/transfers":
        return this.settle(init);
      case "POST /api/v1/session/undo":
        return this.undo(init);
      case "POST /api/v1/session/undo-choice":
        return this.undoChoice(init);
      case "POST /api/v1/session/files":
        return this.openFile(init);
      case "DELETE /api/v1/session":
        return this.changeSession(init, () => [], true);
      case "POST /api/v1/session/history":
        return this.openHistory(init);
      case "GET /api/v1/session/history":
        return this.session.history_name === null
          ? refuse(404, "NOT_FOUND")
          : Response.json({
              ...this.history,
              name: this.session.history_name,
              revision: this.session.revision,
            });
      case "GET /api/v1/session/history/category-map":
        return this.noHistory() ?? this.namesAnswer();
      case "PUT /api/v1/session/history/category-map":
        return this.chooseNames(init);
      case "GET /api/v1/session/history/proposals":
        return (
          this.noHistory() ??
          Response.json({
            ...this.proposals,
            revision: this.session.revision,
          })
        );
      case "GET /api/v1/session/history/replay":
        this.replays += 1;
        return this.noHistory() ?? Response.json(this.replay);
      case "POST /api/v1/session/history/approval":
        return this.approve(init);
      case "POST /api/v1/session/history/preview": {
        const draft = JSON.parse(init?.body as string) as HistoryDraft;
        this.historyPreviews.push(draft);
        return (
          this.refused(new Headers(init?.headers)) ??
          this.onHistoryPreview?.() ??
          Response.json(this.historyPreviewOf(draft))
        );
      }
      case "POST /api/v1/history-layouts":
        return this.saveHistoryLayout(init);
      case "PATCH /api/v1/session/history":
        return this.chooseHistoryLayout(init);
      case "DELETE /api/v1/session/history":
        return this.changeSession(init, (files) => files, true);
      case "POST /api/v1/import-profiles":
        return this.saveLayout(init);
      default:
        if (request.startsWith("PATCH /api/v1/accounts/"))
          return this.changeAccount(path.split("/").at(-1), init);
        if (path.endsWith("/try-bank")) {
          const { institution } = JSON.parse(init?.body as string) as Account;
          this.banksTried.push(institution);
          return this.refused(new Headers(init?.headers)) ?? this.onTryBank();
        }
        if (path.endsWith("/merge"))
          return this.mergeCategory(path.split("/").at(-2), init);
        if (path.startsWith("/api/v1/categories/"))
          return this.changeCategory(path.split("/").at(-1), init);
        if (request.startsWith("PATCH /api/v1/target-profiles/"))
          return this.switchTarget(path.split("/").at(-1) ?? "", init);
        if (path.startsWith("/api/v1/payee-defaults/"))
          return path.endsWith("/bring-back")
            ? this.bringBackChoice(path.split("/").at(-2), init)
            : this.changeChoice(path.split("/").at(-1), init);
        if (path.startsWith("/api/v1/payees/"))
          return this.changePayee(path.split("/").slice(4), init);
        if (request.startsWith("POST /api/v1/session/files/"))
          return this.preview(init);
        if (path.startsWith("/api/v1/session/files/"))
          return this.oneFile(path.split("/").at(-1) ?? "", init);
        throw new Error(`The page must not ask for ${request}`);
    }
  });

  private savedTargets() {
    return this.targets.map(({ is_builtin, ...definition }) => ({
      key: definition.key,
      program: definition.program,
      format: definition.format,
      version: 1,
      is_builtin,
      is_active: !this.targetsOff.includes(definition.key),
      revision: is_builtin ? null : this.targetRevision,
      definition: this.brokenTargets.includes(definition.key)
        ? null
        : definition,
    }));
  }

  /** Saves a new profile, or a new version if there is a revision. */
  private saveTarget(init?: RequestInit): Response {
    const headers = new Headers(init?.headers);
    const refused = this.refused(headers);
    if (refused) return refused;
    const { definition } = JSON.parse(init?.body as string) as {
      definition: TargetDefinition;
    };
    const revision = headers.get("If-Match");
    this.savedDefinitions.push({ definition, revision });
    if (this.refuseTarget) {
      const [status, code] = this.refuseTarget;
      this.refuseTarget = null;
      return refuse(status, code);
    }
    if (revision !== null) {
      if (revision !== `"${String(this.targetRevision)}"`)
        return refuse(412, "OLD_REVISION");
      this.targetRevision += 1;
    }
    const saved = { ...definition, is_builtin: false };
    this.targets = this.targets.some((one) => one.key === definition.key)
      ? this.targets.map((one) => (one.key === definition.key ? saved : one))
      : [...this.targets, saved];
    return Response.json(
      this.savedTargets().find((one) => one.key === definition.key),
    );
  }

  private switchTarget(key: string, init?: RequestInit): Response {
    const headers = new Headers(init?.headers);
    const refused = this.refused(headers);
    if (refused) return refused;
    const change = JSON.parse(init?.body as string) as { is_active: boolean };
    if ("definition" in change) return this.saveTarget(init);
    const revision = headers.get("If-Match");
    this.targetChanges.push({ key, change, revision });
    if (revision !== `"${String(this.targetRevision)}"`)
      return refuse(412, "OLD_REVISION");
    this.targetRevision += 1;
    this.targetsOff = this.targetsOff.filter((one) => one !== key);
    if (!change.is_active) this.targetsOff.push(key);
    return Response.json(this.savedTargets().find((one) => one.key === key));
  }

  private fileAccount(): string | null {
    return this.session.files[0]?.account_id ?? null;
  }

  private preview(init?: RequestInit): Promise<Response> {
    const draft = JSON.parse(init?.body as string) as LayoutDraft;
    this.previews.push(draft);
    return (
      this.onPreview?.(draft) ??
      Promise.resolve(Response.json(this.previewOf(draft)))
    );
  }

  private saveLayout(init?: RequestInit): Response {
    const refused =
      this.refused(new Headers(init?.headers)) ?? this.onSaveLayout?.();
    if (refused) return refused;
    const { definition } = JSON.parse(init?.body as string) as {
      definition: Layout;
    };
    this.layouts.push(definition);
    return Response.json({}, { status: 201 });
  }

  private saveHistoryLayout(init?: RequestInit): Response {
    const refused =
      this.refused(new Headers(init?.headers)) ?? this.onSaveHistoryLayout?.();
    if (refused) return refused;
    const { definition } = JSON.parse(init?.body as string) as {
      definition: HistoryLayout;
    };
    this.historyLayouts.push(definition);
    // It fits the open export, so the page can choose it now.
    this.history.layout_choices = [
      { key: definition.key, name: definition.name },
    ];
    return Response.json({}, { status: 201 });
  }

  /** Simpler than the real calculation: a match of the bank counts if the payee gives nothing. */
  private async tryPayee(init?: RequestInit): Promise<Response> {
    const { row_ids, payee_id } = JSON.parse(init?.body as string) as {
      row_ids: string[];
      payee_id: string | null;
    };
    this.triedPayees.push(payee_id);
    const answer = await this.onTryPayee?.(payee_id);
    if (answer) return answer;
    const payee = this.payees.find((one) => one.id === payee_id);
    if (!payee && payee_id) return refuse(404, "NOT_FOUND");
    const rows = this.review.filter((row) => row_ids.includes(row.id));
    return Response.json(
      rows.map((row): RowWithPayee => {
        const { category: before, type_with_category } = row;
        // What a person repays was no gift.
        const isRepaid =
          payee?.kind === "person" &&
          payee.ask_each_time &&
          row.type_reason.direction === "money_in";
        const isGift = (id?: string) =>
          isRepaid &&
          this.categories.find((one) => one.id === id)?.template_key ===
            "gifts.gifts";
        const suitable = this.categories.filter(
          (one) =>
            payee?.category_ids.includes(one.id) &&
            one.is_active &&
            !isGift(one.id) &&
            row.suitable_types[one.kind]?.includes(row.type),
        );
        const reason = !payee
          ? "no_payee"
          : row.type === "unknown"
            ? "type_unknown"
            : payee.category_ids.length === 0
              ? "none_chosen"
              : suitable.length === 0
                ? "none_suitable"
                : suitable.length === 1
                  ? "one_possible"
                  : "several_possible";
        const isOfBank =
          suitable.length === 0 &&
          before.reason === "bank_category" &&
          !isGift(before.candidates[0]?.id);
        const ofPayee = this.categories.filter(
          ({ id, kind, is_active }) =>
            row.type === "unknown" &&
            row.type_reason.direction === "money_in" &&
            payee?.category_ids.includes(id) &&
            is_active &&
            kind === "expense" &&
            !isGift(id),
        );
        const asRefund =
          ofPayee.length === 1
            ? ofPayee.map(({ id, name }) => ({ id, name, parent_name: null }))
            : [];
        return {
          row_id: row.id,
          category: isOfBank
            ? before
            : {
                reason,
                candidates: suitable.map(({ id, name }) => ({
                  id,
                  name,
                  parent_name: null,
                })),
                archived_match: before.archived_match,
                day: null,
              },
          as_refund: asRefund[0]
            ? { ...before, reason: "one_possible", candidates: asRefund }
            : null,
          choice: null,
          rule: null,
          type_with_category: this.bankType ?? type_with_category,
          ...(payee && this.withPayee[payee.id]),
        };
      }),
    );
  }

  private findRows(init?: RequestInit): Promise<Response> {
    const wanted = JSON.parse(init?.body as string) as RowsToFind;
    this.searches.push(wanted);
    const { limit = 100 } = wanted;
    const matched = this.review.filter(
      (row) =>
        [undefined, row.transfer?.state].includes(
          wanted.transfer ?? undefined,
        ) &&
        (wanted.row_ids?.includes(row.id) ?? true) &&
        [undefined, row.state].includes(wanted.state ?? undefined) &&
        [undefined, row.account_id].includes(wanted.account_id ?? undefined) &&
        (wanted.first_date ?? "") <= row.date &&
        row.date <= (wanted.last_date ?? "9999-12-31") &&
        [undefined, row.is_before_changeover].includes(
          wanted.is_before_changeover ?? undefined,
        ) &&
        row.original_text.includes(wanted.text ?? ""),
    );
    const sideOf = (row: ReviewRow) =>
      row.transfer?.state === "paired"
        ? this.review.find((one) => one.id === row.transfer?.others[0]?.row_id)
        : undefined;
    const found = wanted.pairs_as_one
      ? matched.filter((row) => {
          const other = sideOf(row);
          return (
            !other || row.amount.startsWith("-") || !matched.includes(other)
          );
        })
      : matched;
    let { offset = 0 } = wanted;
    if (wanted.from_row_id) {
      const from = this.review.findIndex(
        (row) => row.id === wanted.from_row_id,
      );
      if (from < 0) return Promise.resolve(refuse(404, "NOT_FOUND"));
      offset = found.filter((row) => this.review.indexOf(row) < from).length;
    }
    const shown = found.slice(offset, offset + limit);
    const transfers = new Map<string, number>();
    for (const { transfer } of this.review)
      if (transfer)
        transfers.set(transfer.state, (transfers.get(transfer.state) ?? 0) + 1);
    const states = new Map<ReviewRow["state"], number>();
    for (const { state } of this.review)
      states.set(state, (states.get(state) ?? 0) + 1);
    return (
      this.onReadRows?.() ??
      Promise.resolve(
        Response.json({
          revision: this.session.revision,
          rows: shown,
          other_sides: shown
            .flatMap((row) => sideOf(row) ?? [])
            .filter((row) => !shown.includes(row)),
          found: found.length,
          rows_found: matched.length,
          offset,
          states: [...states].map(([state, rows]) => ({ state, rows })),
          transfers: [...transfers].map(([state, rows]) => ({ state, rows })),
          confirmed_before_changeover: this.review.filter(
            (row) => row.is_before_changeover && row.state === "confirmed",
          ).length,
          undo_steps: this.steps.length,
          has_brands: true,
        }),
      )
    );
  }

  private decide(init?: RequestInit): Response {
    const headers = new Headers(init?.headers);
    const decision = JSON.parse(init?.body as string) as Decision;
    const revision = headers.get("If-Match");
    this.decisions.push({ decision, revision });
    const refused = this.refused(headers);
    if (refused) return refused;
    if (revision !== this.revision()) return refuse(412, "OLD_REVISION");
    const answer = this.onDecide?.(decision);
    if (answer) return answer;
    this.steps.push(this.review);
    const state = {
      confirm: "confirmed",
      correct: "confirmed",
      unknown: "marked_unknown",
      leave_out: "left_out",
      put_back: "needs_review",
    } as const;
    this.review = this.review.map((row) =>
      decision.row_ids.includes(row.id)
        ? { ...row, state: state[decision.action], can_be_confirmed: false }
        : row,
    );
    return this.decided(decision.row_ids.length, {
      became_ready: this.becameReady,
    });
  }

  private settle(init?: RequestInit): Response {
    const headers = new Headers(init?.headers);
    const settling = JSON.parse(init?.body as string) as TransferToSettle;
    const revision = headers.get("If-Match");
    this.settled.push({ settling, revision });
    const refused = this.refused(headers);
    if (refused) return refused;
    if (revision !== this.revision()) return refuse(412, "OLD_REVISION");
    const answer = this.onSettle?.(settling);
    if (answer) return answer;
    this.steps.push(this.review);
    this.review = this.afterSettling ?? this.review;
    return this.decided(settling.row_ids.length);
  }

  private undo(init?: RequestInit): Response {
    const headers = new Headers(init?.headers);
    const refused = this.refused(headers);
    if (refused) return refused;
    if (headers.get("If-Match") !== this.revision())
      return refuse(412, "OLD_REVISION");
    this.review = this.steps.pop() ?? this.review;
    return this.decided(1, { returned: 0, choice: this.undoneChoice });
  }

  private undoChoice(init?: RequestInit): Response {
    const headers = new Headers(init?.headers);
    this.choicesTakenBack.push(headers.get("If-Match"));
    const refused = this.refused(headers);
    if (refused) return refused;
    if (headers.get("If-Match") !== this.revision())
      return refuse(412, "OLD_REVISION");
    if (this.onUndoChoice) return this.onUndoChoice();
    this.somethingChanged();
    return Response.json({ revision: this.session.revision });
  }

  private decided(rows: number, more = {}): Response {
    this.somethingChanged();
    return Response.json({
      revision: this.session.revision,
      rows,
      undo_steps: this.steps.length,
      refunds_back: this.refundsBack,
      ...more,
    });
  }

  /** What a decision and a changed setting do, also in another tab. */
  somethingChanged() {
    this.session = { ...this.session, revision: this.session.revision + 1 };
  }

  private revision() {
    return `"${String(this.session.revision)}"`;
  }

  private openFile(init?: RequestInit): Response {
    const headers = new Headers(init?.headers);
    const refused = this.refused(headers);
    if (refused) return refused;
    const encoded = headers.get("X-File-Name");
    this.uploads.push({
      name: encoded,
      type: headers.get("Content-Type"),
      body: init?.body,
    });
    const name = decodeURIComponent(encoded ?? "");
    const other = this.onOpen?.(name);
    if (other) return other;
    const id = `file-${String(this.uploads.length)}`;
    return this.newSession([...this.session.files, newFile(id, name)]);
  }

  private oneFile(id: string, init?: RequestInit): Response {
    if (!this.session.files.some((file) => file.id === id))
      return refuse(404, "NOT_FOUND");
    if (!init?.method) return Response.json(this.rows);
    if (init.method === "DELETE")
      return this.changeSession(init, (files) =>
        files.filter((one) => one.id !== id),
      );
    const change = JSON.parse(init.body as string) as {
      account_id?: string;
      profile_key?: string;
    };
    this.fileChanges.push(change);
    const layout = [
      ...(this.session.files.find((file) => file.id === id)?.layout_choices ??
        []),
      ...this.layouts,
    ].find((one) => one.key === change.profile_key);
    if (change.profile_key !== undefined && !layout)
      return refuse(409, "LAYOUT_DOES_NOT_FIT");
    return this.changeSession(init, (files) =>
      files.map((file) => {
        if (file.id !== id) return file;
        const changed = {
          ...file,
          account_id: change.account_id ?? file.account_id,
          ...(layout && {
            profile_key: layout.key,
            profile_name: layout.name,
            layout_choices: [],
          }),
        };
        const readable = changed.account_id && changed.profile_key;
        return { ...changed, reading: readable ? this.reading : null };
      }),
    );
  }

  private changeSession(
    init: RequestInit | undefined,
    change: (files: OpenFile[]) => OpenFile[],
    closesHistory = false,
  ): Response {
    const headers = new Headers(init?.headers);
    const refused = this.refused(headers);
    if (refused) return refused;
    if (headers.get("If-Match") !== this.revision())
      return refuse(412, "OLD_REVISION");
    if (closesHistory) this.session = { ...this.session, history_name: null };
    return this.newSession(change(this.session.files));
  }

  private namesAnswer(): Response {
    return Response.json({
      revision: this.session.revision,
      names: this.categoryNames,
      names_not_shown: this.namesNotShown,
    });
  }

  /** Replaces all choices. A new category exists afterwards, so its choice is to use it. */
  private chooseNames(init?: RequestInit): Response {
    const headers = new Headers(init?.headers);
    const refused = this.refused(headers);
    if (refused) return refused;
    const { choices } = JSON.parse(init?.body as string) as {
      choices: NameToChoose[];
    };
    const revision = headers.get("If-Match");
    this.nameChoices.push({ choices, revision });
    if (this.onChooseNames) return this.onChooseNames();
    if (revision !== this.revision()) return refuse(412, "OLD_REVISION");
    for (const { name, action, kind } of choices)
      if (action === "add")
        this.categories = [
          ...this.categories,
          {
            id: `new-${name}`,
            name,
            description: "",
            kind: kind ?? "expense",
            parent_id: null,
            template_key: null,
            is_active: true,
            revision: 1,
          },
        ];
    this.categoryNames = this.categoryNames.map((one) => {
      const found = choices.find(({ name }) => name === one.name);
      const added = found?.action === "add";
      return {
        ...one,
        cannot_add: added ? "exists" : one.cannot_add,
        choice: !found
          ? null
          : {
              action: added ? "use" : found.action,
              category_id: added
                ? `new-${one.name}`
                : (found.category_id ?? null),
            },
      };
    });
    this.somethingChanged();
    return this.namesAnswer();
  }

  /** Saves the payees, so they are no proposals any more, except for what `stays` says. */
  private approve(init?: RequestInit): Response {
    const headers = new Headers(init?.headers);
    const refused = this.refused(headers);
    if (refused) return refused;
    const { payees, left_out } = JSON.parse(init?.body as string) as {
      payees: PayeeToApprove[];
      left_out: LeftOut[];
    };
    const revision = headers.get("If-Match");
    this.approvals.push({ payees, left_out, revision });
    if (this.onApprove) return this.onApprove();
    if (revision !== this.revision()) return refuse(412, "OLD_REVISION");
    const names = payees.map(({ name }) => name);
    this.somethingChanged();
    const total = (of: (one: PayeeToApprove) => number) =>
      payees.reduce((sum, one) => sum + of(one), 0);
    const answer: Learned = {
      revision: this.session.revision,
      new_payees: total(({ kind }) => (kind ? 1 : 0)),
      texts: total((one) => one.texts.length),
      choices: total((one) => one.choices.length),
      possible_categories: total((one) => one.category_ids.length),
      became_ready: 0,
      rows_back_to_review: 0,
      back_because: [],
      ...this.learned,
    };
    this.proposals = {
      ...this.proposals,
      payees: this.proposals.payees
        .flatMap((one) =>
          names.includes(one.budget_name)
            ? this.stays.filter((some) => some.budget_name === one.budget_name)
            : one,
        )
        .map((one) => {
          const left = left_out.find(({ name }) => name === one.budget_name);
          return left ? remember(one, left) : one;
        }),
      renamed: [
        ...this.proposals.renamed,
        ...payees.flatMap(({ name, new_name }) =>
          new_name ? [{ budget_name: name, name: new_name }] : [],
        ),
      ],
    };
    return Response.json(answer);
  }

  private openHistory(init?: RequestInit): Response {
    const headers = new Headers(init?.headers);
    const refused = this.refused(headers) ?? this.onOpenHistory?.();
    if (refused) return refused;
    const encoded = headers.get("X-File-Name") ?? "";
    this.uploads.push({
      name: encoded,
      type: headers.get("Content-Type"),
      body: init?.body,
    });
    this.session = {
      ...this.session,
      revision: this.session.revision + 1,
      history_name: decodeURIComponent(encoded),
    };
    return Response.json(this.history, { status: 201 });
  }

  /** Refuses as long as there is nothing to learn from. */
  private noHistory(): Response | null {
    if (this.session.history_name === null) return refuse(404, "NOT_FOUND");
    return this.history.layout_key === null
      ? refuse(409, "HISTORY_WITHOUT_LAYOUT")
      : null;
  }

  private chooseHistoryLayout(init?: RequestInit): Response {
    const headers = new Headers(init?.headers);
    const refused = this.refused(headers);
    if (refused) return refused;
    if (headers.get("If-Match") !== this.revision())
      return refuse(412, "OLD_REVISION");
    const { layout_key } = JSON.parse(init?.body as string) as {
      layout_key: string;
    };
    const layout = this.history.layout_choices.find(
      ({ key }) => key === layout_key,
    );
    if (!layout) return refuse(409, "LAYOUT_DOES_NOT_FIT");
    this.history = {
      ...exampleHistory(),
      layout_key,
      layout_name: layout.name,
    };
    this.newSession(this.session.files);
    return Response.json(this.history);
  }

  private newSession(files: OpenFile[]): Response {
    const used = new Set(files.flatMap((file) => file.account_id ?? []));
    this.session = {
      ...this.session,
      revision: this.session.revision + 1,
      files,
      accounts: [...used].map((account_id) => ({
        account_id,
        totals: this.reading.totals,
      })),
    };
    return Response.json(this.session);
  }

  private async change(init?: RequestInit): Promise<Response> {
    const { change, revision, refused } = this.receive<Preferences>(init);
    if (refused) return refused;
    if (revision !== `"${String(this.saved.revision)}"`)
      return refuse(412, "OLD_REVISION");
    this.saved = {
      ...this.saved,
      ...change,
      revision: this.saved.revision + 1,
    };
    return Promise.resolve(Response.json(this.saved));
  }

  private async addAccount(init?: RequestInit): Promise<Response> {
    const { change, refused } = this.receive<NewAccount>(init);
    if (refused) return refused;
    const account = {
      ...(change as Account),
      id: `id-${String(this.accounts.length + 1)}`,
      is_active: true,
      revision: 1,
    };
    this.accounts = [...this.accounts, account];
    return Response.json(account, { status: 201 });
  }

  private async changeAccount(
    id: string | undefined,
    init?: RequestInit,
  ): Promise<Response> {
    const { change, revision, refused } = this.receive<
      Account & { take_texts: boolean }
    >(init);
    if (refused) return refused;
    const old = this.accounts.find((account) => account.id === id);
    if (!old) return refuse(404, "NOT_FOUND");
    if (revision !== `"${String(old.revision)}"`)
      return refuse(412, "OLD_REVISION");
    const { take_texts, ...values } = change;
    const account = { ...old, ...values, revision: old.revision + 1 };
    this.accounts = this.accounts.map((one) => (one === old ? account : one));
    return Response.json(
      take_texts ? { ...account, texts: this.rename } : account,
    );
  }

  /** The changeover dates that the page saved for several accounts at once. */
  dates: DateForAccounts[] = [];

  private async setDates(init?: RequestInit): Promise<Response> {
    const wanted = JSON.parse(init?.body as string) as DateForAccounts;
    this.dates.push(wanted);
    const refused =
      this.refused(new Headers(init?.headers)) ?? (await this.onChange?.());
    if (refused) return refused;
    const { changeover_date, revisions } = wanted;
    const isOld = Object.entries(revisions).some(
      ([id, revision]) =>
        this.accounts.find((one) => one.id === id)?.revision !== revision,
    );
    if (isOld) return refuse(412, "OLD_REVISION");
    this.accounts = this.accounts.map((one) =>
      one.id in revisions
        ? { ...one, changeover_date, revision: one.revision + 1 }
        : one,
    );
    return Response.json(this.accounts.filter(({ id }) => id in revisions));
  }

  private hasPayee(name: string): boolean {
    return this.payees.some(
      (payee) =>
        payee.is_active &&
        payee.aliases.some(({ match, text }) =>
          match === "prefix" ? name.startsWith(text) : name === text,
        ),
    );
  }

  private async addPayee(init?: RequestInit): Promise<Response> {
    const { change, refused } = this.receive<NewPayee>(init);
    if (refused) return refused;
    const id = `payee-${String(this.payees.length + 1)}`;
    const payee = {
      ...(change as Payee),
      id,
      aliases: (change.aliases ?? []).map((text) => savedText(text, id)),
      category_ids: change.category_ids ?? [],
      is_active: true,
      revision: 1,
    };
    this.payees = [...this.payees, payee];
    this.somethingChanged();
    return Response.json(payee, { status: 201 });
  }

  /** Changes a payee, or adds, changes or removes one of its texts. */
  private async changePayee(
    [id, , textId]: string[],
    init?: RequestInit,
  ): Promise<Response> {
    const { change, revision, refused } = this.receive<Payee & NewText>(init);
    if (refused) return refused;
    const old = this.payees.find((payee) => payee.id === id);
    if (!old) return refuse(404, "NOT_FOUND");
    if (revision !== `"${String(old.revision)}"`)
      return refuse(412, "OLD_REVISION");
    if (init?.method === "DELETE" && textId === undefined) {
      this.payees = this.payees.filter((one) => one !== old);
      this.payeeDefaults = this.payeeDefaults.filter(
        (one) => one.payee_id !== id,
      );
      return new Response(null, { status: 204 });
    }
    const payee = { ...old, revision: old.revision + 1 };
    if (init?.method === "POST")
      payee.aliases = [
        ...old.aliases,
        savedText(change as NewText, `text-${String(payee.revision)}`),
      ];
    else if (textId === undefined) Object.assign(payee, change);
    else if (init?.method === "DELETE")
      payee.aliases = old.aliases.filter((text) => text.id !== textId);
    else
      payee.aliases = old.aliases.map((text) =>
        text.id === textId ? savedText({ ...text, ...change }, textId) : text,
      );
    this.payees = this.payees.map((one) => (one === old ? payee : one));
    this.payeeDefaults = this.payeeDefaults.map((one) =>
      one.payee_id === id ? { ...one, payee_revision: payee.revision } : one,
    );
    this.somethingChanged();
    return Response.json(payee);
  }

  /** Changes or deletes an "always" choice. That is a change of its payee. */
  private async changeChoice(
    id: string | undefined,
    init?: RequestInit,
  ): Promise<Response> {
    const { change, revision, refused } =
      this.receive<PayeeDefaultChange>(init);
    if (refused) return refused;
    if (this.onChangeChoice) return this.onChangeChoice();
    const old = this.payeeDefaults.find((one) => one.id === id);
    const payee = this.payees.find((one) => one.id === old?.payee_id);
    if (!old || !payee) return refuse(404, "NOT_FOUND");
    if (revision !== `"${String(payee.revision)}"`)
      return refuse(412, "OLD_REVISION");
    const next = payee.revision + 1;
    this.payees = this.payees.map((one) =>
      one === payee ? { ...one, revision: next } : one,
    );
    this.payeeDefaults = this.payeeDefaults
      .filter((one) => one !== old || init?.method !== "DELETE")
      .map((one) => (one === old ? { ...one, ...change } : one))
      .map((one) =>
        one.payee_id === payee.id ? { ...one, payee_revision: next } : one,
      );
    this.somethingChanged();
    if (init?.method !== "DELETE")
      return Response.json({
        ...this.payeeDefaults.find((one) => one.id === id),
        ...this.rowChanges,
      });
    this.deletedChoices.push(old);
    return Response.json(this.rowChanges);
  }

  private async bringBackChoice(
    id: string | undefined,
    init?: RequestInit,
  ): Promise<Response> {
    const { refused } = this.receive(init);
    if (refused) return refused;
    const old = this.deletedChoices.find((one) => one.id === id);
    const payee = this.payees.find((one) => one.id === old?.payee_id);
    if (!old || !payee) return refuse(404, "NOT_FOUND");
    if (!this.categories.some((one) => one.id === old.category_id))
      return refuse(409, "UNKNOWN_CATEGORY");
    const place = (one: PayeeDefault) =>
      [one.payee_id, one.direction, one.account_id].join();
    if (this.payeeDefaults.some((one) => place(one) === place(old)))
      return refuse(409, "CHOICE_EXISTS");
    const next = payee.revision + 1;
    this.payees = this.payees.map((one) =>
      one === payee ? { ...one, revision: next } : one,
    );
    this.payeeDefaults = [...this.payeeDefaults, old].map((one) =>
      one.payee_id === payee.id ? { ...one, payee_revision: next } : one,
    );
    this.deletedChoices = this.deletedChoices.filter((one) => one !== old);
    this.somethingChanged();
    return Response.json({
      ...this.payeeDefaults.find((one) => one.id === id),
      ...this.rowChanges,
    });
  }

  private async addCategory(init?: RequestInit): Promise<Response> {
    const { change, refused } = this.receive<NewCategory>(init);
    if (refused) return refused;
    const parent = this.categories.find((one) => one.id === change.parent_id);
    if (!parent && !change.kind) return refuse(409, "WRONG_PARENT");
    const same = this.categories.find(
      (one) =>
        one.parent_id === (parent?.id ?? null) &&
        one.name.toLowerCase() === change.name?.toLowerCase(),
    );
    if (same)
      return refuse(
        409,
        same.is_active
          ? "CATEGORY_NAME_TAKEN"
          : "CATEGORY_NAME_TAKEN_BY_ARCHIVED",
      );
    const category: Category = {
      description: "",
      parent_id: null,
      ...(change as Pick<Category, "name">),
      id: `category-${String(this.categories.length + 1)}`,
      kind: parent?.kind ?? change.kind ?? "expense",
      template_key: null,
      is_active: true,
      revision: 1,
    };
    this.categories = [...this.categories, category];
    this.somethingChanged(); // open rows can depend on the categories
    return Response.json(category, { status: 201 });
  }

  private async addStarter(init?: RequestInit): Promise<Response> {
    const { refused } = this.receive(init);
    if (refused) return refused;
    if (this.categories.length > 0) return refuse(409, "CATEGORIES_EXIST");
    this.categories = this.starter.flatMap(({ children, ...main }) =>
      [main, ...children].map(({ name, description, kind }, place) => ({
        id: place === 0 ? main.name : `${main.name}-${name}`,
        name,
        description,
        kind,
        parent_id: place === 0 ? null : main.name,
        template_key: name,
        is_active: true,
        revision: 1,
      })),
    );
    return Response.json(this.categories, { status: 201 });
  }

  /** Replaces all of them, with the texts in lower case as in the program. */
  private saveBankCategories(init?: RequestInit): Response | Promise<Response> {
    const { change, revision, refused } = this.receive<BankCategories>(init);
    if (refused) return refused;
    if (revision !== `"${String(this.bankCategories.revision)}"`)
      return refuse(412, "OLD_REVISION");
    this.bankCategories = {
      revision: this.bankCategories.revision + 1,
      mappings: (change.mappings ?? []).map((one) => ({
        ...one,
        institution: one.institution.toLowerCase(),
        bank_category: one.bank_category.toLowerCase(),
      })),
    };
    return Response.json(this.bankCategories);
  }

  /** Gives the payees another category and deletes the old one. */
  private async mergeCategory(
    id: string | undefined,
    init?: RequestInit,
  ): Promise<Response> {
    const { change, revision, refused } = this.receive<{ into_id: string }>(
      init,
    );
    if (refused) return refused;
    const old = this.categories.find((one) => one.id === id);
    if (!old) return refuse(404, "NOT_FOUND");
    if (revision !== `"${String(old.revision)}"`)
      return refuse(412, "OLD_REVISION");
    const concerned = this.payees.filter((one) =>
      one.category_ids.includes(old.id),
    );
    this.payees = this.payees.map((one) =>
      concerned.includes(one)
        ? {
            ...one,
            revision: one.revision + 1,
            category_ids: [
              ...new Set(
                one.category_ids.map((other) =>
                  other === id ? (change.into_id ?? "") : other,
                ),
              ),
            ],
          }
        : one,
    );
    this.categories = this.categories.filter((one) => one !== old);
    const { mappings, revision: before } = this.bankCategories;
    const moved = mappings.filter((one) => one.category_id === id).length;
    this.bankCategories = {
      revision: before + (moved > 0 ? 1 : 0),
      mappings: mappings.map((one) =>
        one.category_id === id
          ? { ...one, category_id: change.into_id ?? "" }
          : one,
      ),
    };
    const choices = this.payeeDefaults.filter((one) => one.category_id === id);
    this.payeeDefaults = this.payeeDefaults.map((one) =>
      choices.includes(one)
        ? { ...one, category_id: change.into_id ?? "" }
        : one,
    );
    const rules = this.rules.filter((one) => one.category_id === id);
    this.rules = this.rules.map((one) =>
      rules.includes(one) ? { ...one, category_id: change.into_id ?? "" } : one,
    );
    return Response.json({
      payees: concerned.length,
      bank_categories: moved,
      payee_defaults: choices.length,
      rules: rules.length,
    });
  }

  /** Changes or deletes a category. Archiving also archives those below it. */
  private async changeCategory(
    id: string | undefined,
    init?: RequestInit,
  ): Promise<Response> {
    const { change, revision, refused } = this.receive<Category>(init);
    if (refused) return refused;
    const old = this.categories.find((one) => one.id === id);
    if (!old) return refuse(404, "NOT_FOUND");
    if (revision !== `"${String(old.revision)}"`)
      return refuse(412, "OLD_REVISION");
    if (init?.method === "DELETE") {
      if (this.categories.some((one) => one.parent_id === id))
        return refuse(409, "CATEGORY_IN_USE");
      this.categories = this.categories.filter((one) => one !== old);
      return new Response(null, { status: 204 });
    }
    const category = { ...old, ...change, revision: old.revision + 1 };
    this.categories = this.categories.map((one) =>
      one === old
        ? category
        : one.parent_id === id && change.is_active === false
          ? { ...one, is_active: false, revision: one.revision + 1 }
          : one,
    );
    this.somethingChanged();
    return Response.json(category);
  }

  private receive<Content>(init?: RequestInit) {
    const headers = new Headers(init?.headers);
    const body = (init?.body ?? "null") as string;
    const change = JSON.parse(body) as Partial<Content>;
    const revision = headers.get("If-Match");
    this.changes.push({ change, revision });
    return { change, revision, refused: this.refusal(headers) };
  }

  private refusal(headers: Headers) {
    if (headers.get("X-TC-Request") !== "1")
      return refuse(403, "NOT_FROM_THE_PAGE");
    return this.onChange?.() ?? null;
  }

  private refused(headers: Headers) {
    return headers.get("X-TC-Request") === "1"
      ? null
      : refuse(403, "NOT_FROM_THE_PAGE");
  }
}

/** Another bank name that means nothing for the texts. */
export const NO_TEXTS: BankRename = {
  taken: 0,
  is_copied: false,
  left: [],
  unused: 0,
  categories_taken: 0,
  categories_left: [],
  categories_unused: 0,
};

/** A text that fits nothing in the open files. */
export const NO_ROWS: Trial = {
  fits: 0,
  decides: 0,
  stays_cash: 0,
  goes_to_review: 0,
  names: [],
  names_not_shown: 0,
  takes_from: [],
  chosen_not_recognized: 0,
  shared_start: null,
  files_not_counted: 0,
};

function savedText({ match, text, institution }: NewText, id: string) {
  return {
    id,
    match,
    text: text.toLowerCase(),
    institution: institution?.toLowerCase() ?? null,
  };
}

/** An invented export with one account, in which everything matches. */
export function exampleHistory(): History {
  return {
    revision: 1,
    name: "budget.csv",
    layout_key: "example-budget",
    layout_name: "Example Budget",
    layout_choices: [],
    entries: 1234,
    transfers: 1,
    splits: 2,
    first_date: "2026-10-02",
    last_date: "2026-11-09",
    invalid: [],
    accounts: [{ name: "Checking", account_id: "id-1", rows: 1234 }],
    matches: [
      {
        account_id: "id-1",
        matched: 34,
        rows_not_matched: 0,
        entries_not_matched: 0,
        rows_not_clear: 0,
        entries_not_clear: 0,
        rows_outside: 0,
        entries_outside: 1200,
        rows: [],
        entries: [],
        not_clear: [],
      },
    ],
    files_not_counted: 0,
    category_names: 0,
    category_names_decided: 0,
  };
}

/** Marks what was left out, as the program does until the export is closed. */
function remember(one: Proposal, left: LeftOut): Proposal {
  const texts = left.texts.map(({ text }) => text);
  return {
    ...one,
    is_left_out: left.is_left_out,
    is_ticked_at_first: !left.is_left_out,
    texts: one.texts.map((some) => ({
      ...some,
      is_left_out: texts.includes(some.text.text),
    })),
    choices: one.choices.map((some) => ({
      ...some,
      is_left_out: left.directions.includes(some.direction),
    })),
    categories: one.categories.map((some) => ({
      ...some,
      is_left_out: left.category_ids.includes(some.category_id),
    })),
  };
}

/** A new store of the budget with one name at one bank, and nothing else. */
export function proposal(
  name: string,
  changes: Partial<Proposal> = {},
): Proposal {
  return {
    budget_name: name,
    name,
    payee_id: null,
    kind: "merchant",
    ask_each_time: false,
    rows: 3,
    texts: [proposedText(name.toLowerCase())],
    choices: [],
    categories: [],
    is_recognized: false,
    is_left_out: false,
    is_ticked_at_first: !changes.texts?.some(
      (text) => text.also_fits.length > 0,
    ),
    ...changes,
  };
}

export function proposedText(
  text: string,
  changes: Partial<Proposal["texts"][number]> = {},
): Proposal["texts"][number] {
  return {
    text: { match: "exact", text, institution: "Example Bank" },
    names: [text],
    rows: 3,
    also_fits: [],
    also_fits_not_shown: 0,
    is_left_out: false,
    ...changes,
  };
}

/** A name of the budget that nobody has decided about, and that can be added. */
export function categoryName(
  name: string,
  changes: Partial<CategoryName> = {},
): CategoryName {
  return {
    name,
    rows: 12,
    choice: null,
    suggested: null,
    cannot_add: null,
    kind: "expense",
    kind_is_fixed: false,
    also_adds: null,
    ...changes,
  };
}

export type ExampleTarget = TargetDefinition & { is_builtin: boolean };

/** A program that keeps everything, and one that keeps nothing. */
export function exampleTargets(): ExampleTarget[] {
  return [
    {
      is_builtin: true,
      key: "simple-csv",
      program: "Simple Budget",
      format: "csv",
      tested_versions: [],
      schema_version: 1,
      copied_from: null,
      steps_to_check: false,
      options: {
        date_format: "YYYY-MM-DD",
        accounts_per_file: "one",
        money_out: "negative",
        decimal_character: ".",
        category_style: null,
        note: null,
        account_currency: null,
        delimiter: ",",
        columns: [
          { name: "Date", content: "date" },
          { name: "Payee", content: "payee" },
          { name: "Amount", content: "amount" },
        ],
      },
      capabilities: {
        categories: false,
        linked_transfers: "none",
        duplicates: "none",
        account_names: "exact",
      },
      hints: {
        without_category: null,
        saved_file: "An example hint.",
        import_steps: [],
        import_notes: [],
      },
    },
    {
      is_builtin: true,
      key: "full-qif",
      program: "Full Budget",
      format: "qif",
      tested_versions: ["1.0"],
      schema_version: 1,
      copied_from: null,
      steps_to_check: false,
      options: {
        date_format: "YYYY-MM-DD",
        accounts_per_file: "many",
        money_out: "negative",
        decimal_character: ".",
        category_style: { separator: ":", replace: { "/": "-" } },
        note: "original_text",
        account_currency: "in_description",
        delimiter: null,
        columns: null,
      },
      capabilities: {
        categories: true,
        linked_transfers: "same_currency",
        duplicates: "by_number",
        account_names: "any_case_a_to_z",
      },
      hints: {
        without_category: "It uses Unknown.",
        saved_file: null,
        import_steps: ["Copy the example.", "Import the example."],
        import_notes: ["An example surprise."],
      },
    },
  ];
}

/** Totals of an export, for example of 2 rows with -5.00 CAD together. */
export function exportTotals(
  transactions = 0,
  total = "0.00",
  currency_code = "CAD",
) {
  const isOut = total.startsWith("-");
  return {
    currency_code,
    transactions,
    money_in: isOut ? "0.00" : total,
    money_out: isOut ? total : "0.00",
    total,
  };
}

export function accountExport(
  account_id: string,
  parts: Partial<ExportCheck["accounts"][number]> = {},
): ExportCheck["accounts"][number] {
  return {
    account_id,
    is_chosen: true,
    written: exportTotals(),
    undecided: exportTotals(),
    left_out: exportTotals(),
    before_changeover: exportTotals(),
    ...parts,
  };
}

/** A file with three entries. */
export function exportedFile(transfers = 0, entries = 3): Response {
  return new Response("EXAMPLE CONTENT", {
    headers: {
      "Content-Disposition": 'attachment; filename="example.qif"',
      "X-TC-Transactions": String(entries),
      "X-TC-Transfers": String(transfers),
    },
  });
}

/** An export of three entries that nothing stops. */
export function exportCheck(changes: Partial<ExportCheck> = {}): ExportCheck {
  return {
    revision: 1,
    target_revision: null,
    stopped_by: [],
    entries: 3,
    linked_transfers: 0,
    accounts: [accountExport("id-1", { written: exportTotals(3, "-1234.50") })],
    undecided: [],
    same_numbers: [],
    files_not_ready: [],
    unread_rows: [],
    waiting_transfers: { rows: 0, row_ids: [], totals: [] },
    not_chosen: 0,
    losses: [],
    without_category: { rows: 0, row_ids: [] },
    entries_alike: 0,
    changed_names: [],
    changed_notes: 0,
    same_categories: [],
    same_accounts: [],
    accounts_not_writable: [],
    accounts_not_in_budget: null,
    ...changes,
  };
}

export function newFile(id: string, name: string): OpenFile {
  return {
    id,
    name,
    profile_key: "example-bank-csv",
    profile_name: "Example Bank",
    layout_choices: [],
    account_id: null,
    also_open_for: [],
    own_decisions: 0,
    reading: null,
  };
}

/** A file whose layout the program does not know, or that several layouts fit. */
export function fileWithoutLayout(
  id: string,
  name: string,
  choices: OpenFile["layout_choices"] = [],
): OpenFile {
  return {
    ...newFile(id, name),
    profile_key: null,
    profile_name: null,
    layout_choices: choices,
  };
}

/**
 * What the program makes of an invented file with the columns Date, Details, Amount, Status and
 * Category. Its dates fit two formats. It cannot be split with another delimiter than a comma.
 */
/** An invented export with an account that is known here and one that is not. */
export function exampleHistoryPreview(draft: HistoryDraft): HistoryPreview {
  const nothing: HistoryPreview = {
    ...examplePreview({ ...draft, delimiter: "|", type_patterns: [] }, null),
    problem: null,
    reading: null,
  };
  if (draft.delimiter !== ",") return { ...nothing, problem: "broken_header" };
  const columns = (draft.columns ?? {}) as Record<
    string,
    Record<string, unknown> | undefined
  >;
  const complete =
    columns.transaction_date?.format !== undefined &&
    columns.account !== undefined &&
    columns.payee !== undefined &&
    columns.category !== undefined &&
    columns.amount?.money_out !== undefined;
  return {
    ...nothing,
    header: ["Day", "Account", "Payee", "Group", "Category", "Sum", "Kind"],
    first_rows: [
      {
        line: 2,
        values: [
          "10/05/2026",
          "Checking",
          "Corner Shop",
          "Home",
          "Food",
          "-3.50",
          "Payment",
        ],
      },
    ],
    rows: 3,
    suggested: { account: "Account", payee: "Payee", category: "Category" },
    date_formats: ["MM/DD/YYYY", "DD/MM/YYYY"],
    values: {
      ...(columns.entry_type && { entry_type: ["Payment", "Move"] }),
      ...(columns.category && {
        category: columns.main_category
          ? ["Home:Food", "Unknown"]
          : ["Food", "Unknown"],
      }),
    },
    layout_problems: complete
      ? []
      : [{ field: "columns", code: "value_error", message: "Value error" }],
    reading: complete
      ? {
          entries: 2,
          transfers: 1,
          splits: 0,
          first_entries: [
            {
              line: 2,
              date: "2026-10-05",
              amount: "-3.50",
              kind: "ordinary",
              payee: "Corner Shop",
              category: "Food",
              account_id: "id-1",
              currency_code: "CAD",
            },
            {
              line: 3,
              date: "2026-10-06",
              amount: "-100.00",
              kind: "transfer",
              payee: "Vacation",
              category: null,
              account_id: "id-1",
              currency_code: "CAD",
            },
          ],
          invalid: [],
          accounts: [
            { name: "Checking", account_id: "id-1", rows: 2 },
            { name: "Vacation", account_id: null, rows: 1 },
          ],
          totals: [
            {
              account_id: "id-1",
              totals: {
                currency_code: "CAD",
                transactions: 2,
                money_in: "0.00",
                money_out: "-103.50",
              },
            },
          ],
        }
      : null,
  };
}

export function examplePreview(
  draft: LayoutDraft,
  accountId: string | null,
): Preview {
  const nothing: Preview = {
    problem: null,
    header: [],
    first_rows: [],
    rows: 0,
    unreadable: 0,
    empty_lines: 0,
    suggested: {},
    date_formats: [],
    no_header: false,
    values: {},
    layout_problems: [],
    reading: null,
  };
  if (draft.delimiter !== ",") return { ...nothing, problem: "broken_header" };
  const columns = (draft.columns ?? {}) as Record<
    string,
    Record<string, unknown> | undefined
  >;
  const complete =
    columns.transaction_date?.format !== undefined &&
    columns.original_description !== undefined &&
    columns.amount?.money_out !== undefined;
  return {
    ...nothing,
    header: ["Date", "Details", "Amount", "Status", "Category"],
    first_rows: [
      {
        line: 2,
        values: ["10/05/2026", "EXAMPLE CAFE", "-3.50", "Posted", "Food"],
      },
      {
        line: 3,
        values: [
          "10/06/2026",
          "EXAMPLE PAY",
          "2000.00",
          "Pending",
          "Uncategorized",
        ],
      },
    ],
    rows: 2,
    suggested: {
      transaction_date: "Date",
      original_description: "Details",
      amount: "Amount",
    },
    date_formats: ["MM/DD/YYYY", "DD/MM/YYYY"],
    values: {
      status: ["Posted", "Pending"],
      bank_category: ["Food", "Uncategorized"],
    },
    layout_problems: complete
      ? []
      : [{ field: "columns", code: "value_error", message: "Value error" }],
    reading:
      complete && accountId !== null
        ? {
            totals: {
              currency_code: "CAD",
              transactions: 2,
              money_in: "2000.00",
              money_out: "-3.50",
            },
            skipped: 0,
            invalid: 0,
            first_transactions: [
              {
                line: 2,
                date: "2026-10-05",
                amount: "-3.50",
                currency_code: "CAD",
                original_text: "EXAMPLE CAFE",
                cleaned_text: "example cafe",
                type: "expense",
                type_reason: {
                  source: "fallback",
                  direction: "money_out",
                  pattern: null,
                },
                payee: null,
              },
            ],
            invalid_rows: [],
            types: [
              { type: "expense", transactions: 1 },
              { type: "unknown", transactions: 1 },
            ],
            patterns: draft.type_patterns.map(() => ({ fits: 1, decides: 1 })),
          }
        : null,
  };
}

/** An invented row with a suggestion, so that the user only has to agree. */
export function reviewRow(
  id: string,
  other: Partial<ReviewRow> = {},
): ReviewRow {
  return {
    line: 2,
    date: "2026-10-02",
    amount: "-3.50",
    currency_code: "CAD",
    original_text: `EXAMPLE STORE ${id}`,
    cleaned_text: "example store",
    type: "expense",
    type_reason: { source: "fallback", direction: "money_out", pattern: null },
    payee: {
      reason: "text",
      candidates: [{ id: "payee-1", name: "Example Store" }],
      text: { match: "prefix", text: "example", institution: null },
    },
    id,
    file_id: "file-1",
    account_id: "id-1",
    bank_payee: null,
    suggested_payee: null,
    suggestions: [],
    bank_category: null,
    state: "needs_review",
    category: {
      reason: "one_possible",
      candidates: [{ id: "food", name: "Snacks", parent_name: "Food" }],
      archived_match: null,
      day: null,
    },
    as_refund: null,
    earlier_purchases: [],
    purchases_in_review: null,
    choice: null,
    rule: null,
    asks_each_time: false,
    is_before_changeover: false,
    decision: null,
    transfer: null,
    can_be_transfer: false,
    can_be_confirmed: true,
    type_with_category: {
      expense: "expense",
      income: null,
      transfer: null,
      neutral: "expense",
    },
    suitable_types: {
      expense: ["expense", "fee", "refund"],
      income: [],
      transfer: ["transfer_candidate"],
      neutral: ["expense", "transfer_candidate"],
    },
    fitting_type: {
      expense: "expense",
      income: null,
      transfer: "transfer_candidate",
      neutral: null,
    },
    returned_because: null,
    ...other,
  };
}

/** A row that an "always" choice filled in: ready, unless it says something else. */
export function chosenRow(
  id: string,
  choice: Partial<NonNullable<ReviewRow["choice"]>> = {},
  other: Partial<ReviewRow> = {},
): ReviewRow {
  const { effect = "ready" } = choice;
  const category = { id: "food", name: "Snacks", parent_name: "Food" };
  return reviewRow(id, {
    state: effect === "ready" ? "ready" : "needs_review",
    can_be_confirmed: effect !== "ready",
    choice: {
      id: "choice-1",
      type: "expense",
      category,
      is_for_account: false,
      created_on: "2026-12-15",
      effect,
      ...choice,
    },
    category: {
      reason: effect === "archived" ? "one_possible" : "payee_default",
      candidates: [category],
      archived_match: null,
      day: null,
    },
    ...other,
  });
}

/** A row with a rule. Without other rules, "Snacks" gives Food: Snacks. */
export function ruledRow(
  id: string,
  effect: NonNullable<ReviewRow["rule"]>["effect"] = "ready",
  other: Partial<ReviewRow> = {},
  rules: [name: string, category: string][] = [["Snacks", "Snacks"]],
): ReviewRow {
  const found = rules.map(([name, category]) => ({
    id: name,
    name,
    category: { id: category, name: category, parent_name: "Food" },
  }));
  const reasons = {
    disagree: "several_rules",
    archived: "rule_archived",
    other_purchase: "same_purchase",
  } as const;
  return reviewRow(id, {
    state: effect === "ready" ? "ready" : "needs_review",
    can_be_confirmed: !["ready", "disagree", "archived"].includes(effect),
    rule: { effect, rules: found },
    category: {
      reason:
        effect in reasons ? reasons[effect as keyof typeof reasons] : "rule",
      candidates: effect === "archived" ? [] : found.map((one) => one.category),
      archived_match: null,
      day: null,
    },
    ...other,
  });
}

/** A row that could be a transfer between own accounts. Nothing else is known about it. */
export function transferRow(
  id: string,
  transfer: Partial<NonNullable<ReviewRow["transfer"]>> | null,
  other: Partial<ReviewRow> = {},
): ReviewRow {
  return {
    ...incompleteRow(id),
    amount: "-200.00",
    original_text: `EXAMPLE TRANSFER ${id}`,
    type: "transfer_candidate",
    type_with_category: {
      expense: "expense",
      income: null,
      transfer: "transfer_candidate",
      neutral: "transfer_candidate",
    },
    can_be_transfer: true,
    transfer: transfer && {
      state: "waiting",
      others: [],
      has_more: false,
      reason: null,
      may_be_exported: false,
      other_account_id: null,
      must_be_settled: true,
      ...transfer,
    },
    ...other,
  };
}

/** Both sides of a transfer from the account id-1 to id-2, on two days. */
export function pairedRows(other: Partial<ReviewRow> = {}): ReviewRow[] {
  const sides = [
    { id: "out", account_id: "id-1", date: "2026-10-02", amount: "-200.00" },
    { id: "in", account_id: "id-2", date: "2026-10-04", amount: "200.00" },
  ];
  return sides.map((side, index) => {
    const partner = sides[1 - index] ?? side;
    return transferRow(
      side.id,
      {
        state: "paired",
        must_be_settled: false,
        others: [
          {
            row_id: partner.id,
            account_id: partner.account_id,
            date: partner.date,
            original_text: `EXAMPLE TRANSFER ${partner.id}`,
          },
        ],
      },
      {
        ...side,
        can_be_confirmed: true,
        category: {
          reason: "own_transfer",
          candidates: [
            { id: "own", name: "Own Accounts", parent_name: "Transfer" },
          ],
          archived_match: null,
          day: null,
        },
        ...other,
      },
    );
  });
}

/** A row that lacks a payee, so it cannot be confirmed yet. */
export function incompleteRow(id: string): ReviewRow {
  return reviewRow(id, {
    // None of the payees in the tests has this name.
    suggested_payee: "Bank's Store",
    payee: { reason: "no_match", candidates: [], text: null },
    category: {
      reason: "no_payee",
      candidates: [],
      archived_match: null,
      day: null,
    },
    can_be_confirmed: false,
  });
}

export function refuse(status: number, code: string, more = {}): Response {
  return Response.json({ status, code, ...more }, { status });
}

/** A general rule for gas stations. */
export function gasRule(name: string, categoryId: string): Rule {
  return {
    id: name,
    name,
    account_id: null,
    conditions: [{ field: "merchant_type", values: ["gas_station"] }],
    category_id: categoryId,
    priority: "normal",
    mode: "suggest",
    is_active: true,
    revision: 1,
  };
}

/** A link in the menus. After its name, a step also says what it still needs. */
export function menuLink(name: string) {
  const menus = within(screen.getByRole("banner"));
  return menus.getByRole("link", { name: new RegExp(`^${name}( |$)`) });
}

/** Opens the page as the program sends it: the saved colors are already in it. */
export function openPage(program: FakeProgram, address = "#/") {
  vi.stubGlobal("fetch", program.fetch);
  window.location.hash = address;
  document.documentElement.lang = "en";
  document.documentElement.dataset.theme = program.saved.theme;
  document.documentElement.dataset.mode = program.saved.color_mode;
  return render(
    <QueryClientProvider client={createQueryClient()}>
      <App />
    </QueryClientProvider>,
  );
}
