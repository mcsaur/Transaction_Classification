import type { components, paths } from "@/lib/contract";

export type Preferences = components["schemas"]["PreferencesAnswer"];
export type PreferencesChange = components["schemas"]["PreferencesChange"];
export type Account = components["schemas"]["AccountAnswer"];
export type NewAccount = components["schemas"]["AccountToAdd"];
export type AccountChange = components["schemas"]["AccountToChange"];
export type DateForAccounts = components["schemas"]["DateForAccounts"];
export type ChangedAccount = components["schemas"]["ChangedAccountAnswer"];
export type BankRename = components["schemas"]["BankRenameAnswer"];
export type LeftCategory = components["schemas"]["LeftCategoryAnswer"];
export type LeftText = components["schemas"]["LeftTextAnswer"];
export type Session = components["schemas"]["SessionAnswer"];
export type OpenFile = components["schemas"]["FileAnswer"];
export type Totals = components["schemas"]["TotalsAnswer"];
export type History = components["schemas"]["HistoryAnswer"];
export type CategoryNames = components["schemas"]["CategoryNamesAnswer"];
export type CategoryName = CategoryNames["names"][number];
export type NameToChoose = components["schemas"]["NameToChoose"];
export type Proposals = components["schemas"]["ProposalsAnswer"];
export type Proposal = Proposals["payees"][number];
export type Replay = components["schemas"]["ReplayAnswer"];
export type PayeeToApprove = components["schemas"]["PayeeToApprove"];
export type LeftOut = components["schemas"]["LeftOutToRemember"];
export type Learned = components["schemas"]["LearnedAnswer"];
export type HistoryMatches = History["matches"][number];
export type FileRows = components["schemas"]["FileRows"];
export type RowPayee = components["schemas"]["RowPayeeAnswer"];
export type RowProblem = FileRows["invalid"][number]["problem"];
export type LayoutDraft = components["schemas"]["LayoutDraft"];
export type Preview = components["schemas"]["PreviewAnswer"];
export type HistoryDraft = components["schemas"]["FileDraft"];
export type HistoryPreview = components["schemas"]["HistoryPreviewAnswer"];
/** What both kinds of files show before their layout is complete. */
export type FirstLook = Omit<HistoryPreview, "reading">;
export type HistoryLayout = components["schemas"]["HistoryLayout"];
export type Layout = components["schemas"]["ImportProfile"];
export type DateFormat = components["schemas"]["DateFormat"];
export type Payee = components["schemas"]["PayeeAnswer"];
export type PayeeText = Payee["aliases"][number];
export type NewPayee = components["schemas"]["PayeeToAdd"];
export type PayeeChange = components["schemas"]["PayeeToChange"];
export type NewText = components["schemas"]["AliasToAdd"];
export type TextToTry = components["schemas"]["TextToTry"];
export type Trial = components["schemas"]["TrialAnswer"];
export type Names = components["schemas"]["NamesAnswer"];
export type NameWithoutPayee = Names["names"][number];
export type Copies = components["schemas"]["CopiesAnswer"];
export type Category = components["schemas"]["CategoryAnswer"];
export type NewCategory = components["schemas"]["CategoryToAdd"];
export type CategoryChange = components["schemas"]["CategoryToChange"];
export type Merge = components["schemas"]["MergeAnswer"];
export type PayeeDefault = components["schemas"]["PayeeDefaultAnswer"];
export type PayeeDefaultChange = components["schemas"]["PayeeDefaultToChange"];
type ChangedChoice = components["schemas"]["ChangedChoiceAnswer"];
/** How many open rows went back to review, and how many are ready now. */
export type RowChanges = components["schemas"]["RowChangesAnswer"];
export type BankCategories = components["schemas"]["MappingsAnswer"];
export type BankCategory = BankCategories["mappings"][number];
export type OpenBankCategories =
  components["schemas"]["OpenBankCategoriesAnswer"];
export type StarterCategory = components["schemas"]["StarterCategoryAnswer"];
export type RowsToFind = Partial<components["schemas"]["RowsToFind"]>;
export type FoundRows = components["schemas"]["RowsAnswer"];
export type ReviewRow = components["schemas"]["RowAnswer"];
export type PayeeToTry = components["schemas"]["PayeeToTry"];
export type RowWithPayee = components["schemas"]["RowWithPayee"];
/** A budget program, as far as the page needs its profile. */
export type Target = Pick<
  components["schemas"]["TargetProfile"],
  | "key"
  | "program"
  | "format"
  | "tested_versions"
  | "capabilities"
  | "hints"
  | "copied_from"
  | "steps_to_check"
> &
  Pick<components["schemas"]["TargetAnswer"], "is_builtin">;
/** A target profile as the list shows it. Also one that is off or cannot be used. */
export type SavedTarget = components["schemas"]["TargetAnswer"];
/** The profile itself, as it is saved. */
export type TargetDefinition = components["schemas"]["TargetProfile"];
export type TargetToSave = TargetDefinition;
export type TargetPreview = components["schemas"]["TargetPreviewAnswer"];
/** Whatever is left out has its usual value. */
export type ExportToCheck = Partial<components["schemas"]["ExportToCheck"]> &
  Pick<components["schemas"]["ExportToCheck"], "target_profile">;
export type ExportCheck = components["schemas"]["ExportAnswer"];
export type Decision = components["schemas"]["RowsToDecide"];
export type TransferToSettle = components["schemas"]["TransfersToSettle"];
export type Settled = components["schemas"]["ChangedRows"];
export type Decided = components["schemas"]["DecidedRows"];
export type Undone = components["schemas"]["UndoneRows"];
export type UndoneChoice = components["schemas"]["UndoneChoice"];
type ChoiceTakenBack = components["schemas"]["ChoiceTakenBack"];
export type Rule = components["schemas"]["RuleAnswer"];
type Problem = components["schemas"]["Problem"];

/** The program refuses changes without this header. Other websites cannot send it. */
const CHANGE = { "X-TC-Request": "1" };
const JSON_BODY = { "Content-Type": "application/json" };

/** Says by its code why something did not work. Never show or check the text of an answer. */
export class ApiError extends Error {
  readonly code: Problem["code"] | "NO_ANSWER";
  /** The open rows that are the reason, if it is not about all of them. */
  readonly rowIds: string[];
  /** The wrong values, for example "body.payees.3.new_name". */
  readonly fields: string[];
  /** The names of the rules that are the reason. */
  readonly ruleNames: string[];

  constructor(
    code: ApiError["code"],
    rowIds: string[] = [],
    fields: string[] = [],
    ruleNames: string[] = [],
  ) {
    super(code);
    this.code = code;
    this.rowIds = rowIds;
    this.fields = fields;
    this.ruleNames = ruleNames;
  }
}

/** The addresses in the contract. Where it names an id, the last part is any text. */
type Address =
  | Exclude<keyof paths, `${string}{${string}`>
  | `/accounts/${string}`
  | `/payees/${string}`
  | `/payee-defaults/${string}`
  | `/categories/${string}`
  | `/target-profiles/${string}`
  | `/session/files/${string}`;

/** Sends a request and returns the answer. Throws an ApiError if it did not work. */
async function ask(path: Address, init?: RequestInit): Promise<Response> {
  let answer: Response;
  try {
    answer = await fetch(`/api/v1${path}`, init);
  } catch {
    throw new ApiError("NO_ANSWER");
  }
  if (answer.ok) return answer;
  let problem: Partial<Problem> = {};
  try {
    problem = (await answer.json()) as Partial<Problem>;
  } catch {
    // Not from the program's own code. The page cannot say more than that it did not work.
  }
  throw new ApiError(
    problem.code ?? "UNEXPECTED_ERROR",
    problem.row_ids,
    problem.errors?.map(({ field }) => field),
    problem.rule_names,
  );
}

export async function getPreferences(): Promise<Preferences> {
  return (await (await ask("/preferences")).json()) as Preferences;
}

/** Changes only what is in the change. The revision says which state it is based on. */
export async function changePreferences(
  change: PreferencesChange,
  revision: number,
): Promise<Preferences> {
  const answer = await ask("/preferences", asPatch(change, revision));
  return (await answer.json()) as Preferences;
}

/** Returns all accounts, sorted by name. */
export async function getAccounts(): Promise<Account[]> {
  return (await (await ask("/accounts")).json()) as Account[];
}

export async function addAccount(account: NewAccount): Promise<Account> {
  const answer = await ask("/accounts", {
    method: "POST",
    headers: { ...CHANGE, ...JSON_BODY },
    body: JSON.stringify(account),
  });
  return (await answer.json()) as Account;
}

/** Changes only what is in the change. The revision says which state it is based on. */
export async function changeAccount(
  id: string,
  change: AccountChange,
  revision: number,
): Promise<ChangedAccount> {
  const path = `/accounts/${encodeURIComponent(id)}` as const;
  const answer = await ask(path, asPatch(change, revision));
  return (await answer.json()) as ChangedAccount;
}

/** Saves one changeover date for several accounts: for all of them, or for none. */
export async function setChangeoverDate(
  wanted: DateForAccounts,
): Promise<Account[]> {
  const answer = await ask("/accounts/changeover-date", asPost(wanted));
  return (await answer.json()) as Account[];
}

/** Says what another bank name of an account means for the saved texts. Saves nothing. */
export async function tryBank(
  id: string,
  institution: string,
): Promise<BankRename> {
  const path = `/accounts/${encodeURIComponent(id)}/try-bank` as const;
  const answer = await ask(path, asPost({ institution }));
  return (await answer.json()) as BankRename;
}

/** Returns all payees with their texts, sorted by name. */
export async function getPayees(): Promise<Payee[]> {
  return (await (await ask("/payees")).json()) as Payee[];
}

export async function addPayee(payee: NewPayee): Promise<Payee> {
  return (await (await ask("/payees", asPost(payee))).json()) as Payee;
}

/** Changes only what is in the change. The revision says which state it is based on. */
export async function changePayee(
  { id, revision }: Payee,
  change: PayeeChange,
): Promise<Payee> {
  const answer = await ask(payeePath(id), asPatch(change, revision));
  return (await answer.json()) as Payee;
}

/** Deletes a payee and its texts. */
export async function deletePayee({ id, revision }: Payee): Promise<void> {
  await ask(payeePath(id), asDelete(revision));
}

/** Returns all categories by kind, each main category followed by those below it. */
export async function getCategories(): Promise<Category[]> {
  return (await (await ask("/categories")).json()) as Category[];
}

export async function addCategory(category: NewCategory): Promise<Category> {
  const answer = await ask("/categories", asPost(category));
  return (await answer.json()) as Category;
}

/** Changes only what is in the change. Archiving also archives the categories below. */
export async function changeCategory(
  { id, revision }: Category,
  change: CategoryChange,
): Promise<Category> {
  const answer = await ask(categoryPath(id), asPatch(change, revision));
  return (await answer.json()) as Category;
}

/** Deletes a category that nothing uses. */
export async function deleteCategory({
  id,
  revision,
}: Category): Promise<void> {
  await ask(categoryPath(id), asDelete(revision));
}

/** Gives everything that uses a category another one, and deletes it. Returns what changed. */
export async function mergeCategory(
  { id, revision }: Category,
  intoId: string,
): Promise<Merge> {
  const path = `${categoryPath(id)}/merge` as const;
  const answer = await ask(path, asPost({ into_id: intoId }, revision));
  return (await answer.json()) as Merge;
}

/** Returns what the user chose with "always for this payee". */
export async function getRules(): Promise<Rule[]> {
  return (await (await ask("/rules")).json()) as Rule[];
}

export async function getPayeeDefaults(): Promise<PayeeDefault[]> {
  return (await (await ask("/payee-defaults")).json()) as PayeeDefault[];
}

/** Changes only what is in the change. The revision is that of the payee. */
export async function changePayeeDefault(
  { id, payee_revision }: PayeeDefault,
  change: PayeeDefaultChange,
): Promise<ChangedChoice> {
  const answer = await ask(
    payeeDefaultPath(id),
    asPatch(change, payee_revision),
  );
  return (await answer.json()) as ChangedChoice;
}

export async function deletePayeeDefault({
  id,
  payee_revision,
}: PayeeDefault): Promise<RowChanges> {
  const answer = await ask(payeeDefaultPath(id), asDelete(payee_revision));
  return (await answer.json()) as RowChanges;
}

/** Saves a deleted choice again exactly as it was. It never replaces another one. */
export async function bringBackPayeeDefault(
  id: string,
): Promise<ChangedChoice> {
  const path = `${payeeDefaultPath(id)}/bring-back` as const;
  const answer = await ask(path, { method: "POST", headers: CHANGE });
  return (await answer.json()) as ChangedChoice;
}

/** Returns the user's categories for the categories of the banks. */
export async function getBankCategories(): Promise<BankCategories> {
  const answer = await ask("/bank-category-mappings");
  return (await answer.json()) as BankCategories;
}

/** Saves these instead of all others. */
export async function saveBankCategories(
  mappings: BankCategory[],
  revision: number,
): Promise<BankCategories> {
  const init = { ...asPost({ mappings }, revision), method: "PUT" };
  const answer = await ask("/bank-category-mappings", init);
  return (await answer.json()) as BankCategories;
}

/** Returns the categories that the banks sent in the open files, the most frequent first. */
export async function getOpenBankCategories(): Promise<OpenBankCategories> {
  const answer = await ask("/session/bank-categories");
  return (await answer.json()) as OpenBankCategories;
}

/** Returns the list that comes with the program. Saves nothing. */
export async function getStarterCategories(): Promise<StarterCategory[]> {
  const answer = await ask("/starter-categories");
  return (await answer.json()) as StarterCategory[];
}

/** Saves that list. The program refuses it if there are categories already. */
export async function addStarterCategories(): Promise<Category[]> {
  const init = { method: "POST", headers: CHANGE };
  return (await (await ask("/starter-categories", init)).json()) as Category[];
}

/** Returns the copies of the settings from before upgrades. */
export async function getCopies(): Promise<Copies> {
  return (await (await ask("/settings-copies")).json()) as Copies;
}

/** Deletes all of them. Returns those that are still there, because a program is using them. */
export async function deleteCopies(): Promise<Copies> {
  const init = { method: "DELETE", headers: CHANGE };
  return (await (await ask("/settings-copies", init)).json()) as Copies;
}

/** Texts belong to their payee: each change needs its revision and gives it a new one. */
export async function addText(
  { id, revision }: Payee,
  text: NewText,
): Promise<Payee> {
  const answer = await ask(`${payeePath(id)}/aliases`, asPost(text, revision));
  return (await answer.json()) as Payee;
}

export async function changeText(
  payee: Payee,
  textId: string,
  text: NewText,
): Promise<Payee> {
  const init = asPatch(text, payee.revision);
  return (await (await ask(textPath(payee, textId), init)).json()) as Payee;
}

export async function removeText(payee: Payee, textId: string): Promise<Payee> {
  const init = asDelete(payee.revision);
  return (await (await ask(textPath(payee, textId), init)).json()) as Payee;
}

/** Returns the names in the open files that no payee has, the most frequent first. */
export async function getNamesWithoutPayee(): Promise<Names> {
  return (await (await ask("/session/names-without-payee")).json()) as Names;
}

/** Says what a text would do to the open rows. Saves and changes nothing. */
export async function tryText(
  text: TextToTry,
  signal: AbortSignal,
): Promise<Trial> {
  const answer = await ask("/session/try-text", { ...asPost(text), signal });
  return (await answer.json()) as Trial;
}

/** Returns a part of the open rows. The filter is in the body, because it can contain a name. */
export async function findRows(
  wanted: RowsToFind,
  signal?: AbortSignal,
): Promise<FoundRows> {
  const answer = await ask("/session/rows", {
    ...asPost(wanted),
    ...(signal && { signal }),
  });
  return (await answer.json()) as FoundRows;
}

/** Returns what rows would show with a payee. Changes nothing. */
export async function tryPayee(
  wanted: PayeeToTry,
  signal: AbortSignal,
): Promise<RowWithPayee[]> {
  const answer = await ask("/session/try-payee", {
    ...asPost(wanted),
    signal,
  });
  return (await answer.json()) as RowWithPayee[];
}

/** Returns every target profile, also those that are off. The shipped ones come first. */
export async function getTargets(): Promise<SavedTarget[]> {
  return (await (await ask("/target-profiles")).json()) as SavedTarget[];
}

/** Switches a profile of the user on or off. */
export async function switchTarget(
  { key, revision }: SavedTarget,
  is_active: boolean,
): Promise<SavedTarget> {
  const answer = await ask(
    `/target-profiles/${encodeURIComponent(key)}`,
    // Only a shipped one has no revision, and the program refuses to change it.
    asPatch({ is_active }, revision ?? 0),
  );
  return (await answer.json()) as SavedTarget;
}

/** Saves a new profile. */
export async function addTarget(
  definition: TargetToSave,
): Promise<SavedTarget> {
  const answer = await ask("/target-profiles", asPost({ definition }));
  return (await answer.json()) as SavedTarget;
}

/** Saves a new version of a profile. The revision says which state it is based on. */
export async function changeTarget(
  definition: TargetToSave,
  revision: number,
): Promise<SavedTarget> {
  const answer = await ask(
    `/target-profiles/${encodeURIComponent(definition.key)}`,
    asPatch({ definition }, revision),
  );
  return (await answer.json()) as SavedTarget;
}

/** Shows what a draft makes of invented entries. Saves nothing. */
export async function previewTarget(
  definition: object,
  signal: AbortSignal,
): Promise<TargetPreview> {
  const answer = await ask("/target-profiles/preview", {
    ...asPost({ definition }),
    signal,
  });
  return (await answer.json()) as TargetPreview;
}

/** Says what an export would write, and what stops it. Changes nothing. */
export async function previewExport(
  wanted: ExportToCheck,
  signal: AbortSignal,
): Promise<ExportCheck> {
  const answer = await ask("/session/export-preview", {
    ...asPost(wanted),
    signal,
  });
  return (await answer.json()) as ExportCheck;
}

/** The finished file, with the counts to compare after the import. */
export interface ExportedFile {
  name: string;
  content: Blob;
  entries: number;
  transfers: number;
}

/** Returns the file, only if nothing has changed since this check. */
export async function exportFile(
  wanted: ExportToCheck,
  checked: Pick<ExportCheck, "revision" | "target_revision">,
): Promise<ExportedFile> {
  const { revision, target_revision } = checked;
  const answer = await ask(
    "/session/export",
    asPost({ ...wanted, target_revision }, revision),
  );
  const { headers } = answer;
  const name = /filename="([^"]+)"/.exec(
    headers.get("Content-Disposition") ?? "",
  )?.[1];
  // Without its name and counts, nobody could compare it.
  if (name === undefined || !headers.has("X-TC-Transactions"))
    throw new ApiError("UNEXPECTED_ERROR");
  return {
    name,
    content: await answer.blob(),
    entries: Number(headers.get("X-TC-Transactions")),
    transfers: Number(headers.get("X-TC-Transfers")),
  };
}

/** Decides about all of these rows, or about none. */
export async function decideRows(
  decision: Decision,
  revision: number,
): Promise<Decided> {
  const answer = await ask("/session/decisions", asPost(decision, revision));
  return (await answer.json()) as Decided;
}

/** Says what the other side of transfers is, for all of these rows or for none. */
export async function settleTransfers(
  settling: TransferToSettle,
  revision: number,
): Promise<Settled> {
  const answer = await ask("/session/transfers", asPost(settling, revision));
  return (await answer.json()) as Settled;
}

/** Takes back the latest decision. */
export async function undoDecision(revision: number): Promise<Undone> {
  const answer = await ask("/session/undo", {
    method: "POST",
    headers: { ...CHANGE, "If-Match": `"${String(revision)}"` },
  });
  return (await answer.json()) as Undone;
}

/** Takes back the "always" choice that was saved with the step that was just undone. */
export async function undoChoice(revision: number): Promise<ChoiceTakenBack> {
  const answer = await ask("/session/undo-choice", {
    method: "POST",
    headers: { ...CHANGE, "If-Match": `"${String(revision)}"` },
  });
  return (await answer.json()) as ChoiceTakenBack;
}

/** Returns the open files and their totals. */
export async function getSession(): Promise<Session> {
  return (await (await ask("/session")).json()) as Session;
}

/** Opens a bank file. The browser sends its bytes; the page never reads the text. */
export async function openFile(file: File): Promise<Session> {
  const answer = await ask("/session/files", asFile(file));
  return (await answer.json()) as Session;
}

/** Opens the export of a budget program. The browser sends its bytes, as for a bank file. */
export async function openHistory(file: File): Promise<void> {
  await ask("/session/history", asFile(file));
}

/** Returns the open export and what matches the bank files. */
export async function getHistory(): Promise<History> {
  return (await (await ask("/session/history")).json()) as History;
}

/** Reads an export that has no layout yet with one that fits. */
export async function chooseHistoryLayout(
  key: string,
  revision: number,
): Promise<void> {
  await ask("/session/history", asPatch({ layout_key: key }, revision));
}

/** Returns the category names of the export, the most frequent first. */
export async function getCategoryNames(): Promise<CategoryNames> {
  const answer = await ask("/session/history/category-map");
  return (await answer.json()) as CategoryNames;
}

/** Replaces all choices for category names, and saves the new categories. */
export async function chooseCategoryNames(
  choices: NameToChoose[],
  revision: number,
): Promise<CategoryNames> {
  const answer = await ask("/session/history/category-map", {
    ...asPost({ choices }, revision),
    method: "PUT",
  });
  return (await answer.json()) as CategoryNames;
}

/** Returns what could be learned from the export, the payees with the most rows first. */
export async function getProposals(): Promise<Proposals> {
  const answer = await ask("/session/history/proposals");
  return (await answer.json()) as Proposals;
}

/** Tests the program with the past rows. Only counts. Can take some seconds for a long budget. */
export async function getReplay(): Promise<Replay> {
  const answer = await ask("/session/history/replay");
  return (await answer.json()) as Replay;
}

/** Saves the approved payees, all or nothing, and remembers what the user left out. */
export async function approveProposals(
  payees: PayeeToApprove[],
  left_out: LeftOut[],
  revision: number,
): Promise<Learned> {
  const answer = await ask(
    "/session/history/approval",
    asPost({ payees, left_out }, revision),
  );
  return (await answer.json()) as Learned;
}

/** Closes the export. The bank files stay open. */
export async function closeHistory(revision: number): Promise<Session> {
  const answer = await ask("/session/history", asDelete(revision));
  return (await answer.json()) as Session;
}

export async function getFileRows(id: string): Promise<FileRows> {
  return (await (await ask(filePath(id))).json()) as FileRows;
}

export async function chooseAccount(
  id: string,
  accountId: string,
  revision: number,
): Promise<Session> {
  const change = { account_id: accountId };
  const answer = await ask(filePath(id), asPatch(change, revision));
  return (await answer.json()) as Session;
}

/** Gives a file one of the layouts that fit it. */
export async function chooseLayout(
  id: string,
  key: string,
  revision: number,
): Promise<Session> {
  const change = { profile_key: key };
  const answer = await ask(filePath(id), asPatch(change, revision));
  return (await answer.json()) as Session;
}

/** Tries a layout that is not saved on a file without one. Changes nothing. */
export async function previewLayout(
  id: string,
  draft: LayoutDraft,
  signal?: AbortSignal,
): Promise<Preview> {
  const answer = await ask(`${filePath(id)}/preview`, {
    method: "POST",
    headers: { ...CHANGE, ...JSON_BODY },
    body: JSON.stringify(draft),
    ...(signal && { signal }),
  });
  return (await answer.json()) as Preview;
}

/** Saves a new layout of the user. */
export async function addLayout(definition: Layout): Promise<void> {
  await ask("/import-profiles", {
    method: "POST",
    headers: { ...CHANGE, ...JSON_BODY },
    body: JSON.stringify({ definition }),
  });
}

/** Tries a layout that is not saved on an export without one. Changes nothing. */
export async function previewHistory(
  draft: HistoryDraft,
  signal: AbortSignal,
): Promise<HistoryPreview> {
  const answer = await ask("/session/history/preview", {
    ...asPost(draft),
    signal,
  });
  return (await answer.json()) as HistoryPreview;
}

/** Saves a new layout of the user for the exports of a budget program. */
export async function addHistoryLayout(
  definition: HistoryLayout,
): Promise<void> {
  await ask("/history-layouts", asPost({ definition }));
}

export async function closeFile(
  id: string,
  revision: number,
): Promise<Session> {
  return (await (
    await ask(filePath(id), asDelete(revision))
  ).json()) as Session;
}

/** Discards all open files. */
export async function finishSession(revision: number): Promise<Session> {
  return (await (await ask("/session", asDelete(revision))).json()) as Session;
}

function filePath(id: string) {
  return `/session/files/${encodeURIComponent(id)}` as const;
}

function payeePath(id: string) {
  return `/payees/${encodeURIComponent(id)}` as const;
}

function payeeDefaultPath(id: string) {
  return `/payee-defaults/${encodeURIComponent(id)}` as const;
}

function categoryPath(id: string) {
  return `/categories/${encodeURIComponent(id)}` as const;
}

function textPath(payee: Payee, textId: string) {
  return `${payeePath(payee.id)}/aliases/${encodeURIComponent(textId)}` as const;
}

function asFile(file: File): RequestInit {
  return {
    method: "POST",
    headers: {
      ...CHANGE,
      "Content-Type": "text/csv",
      "X-File-Name": encodeURIComponent(file.name.toWellFormed()),
    },
    body: file,
  };
}

function asPost(content: object, revision?: number): RequestInit {
  return {
    method: "POST",
    headers: {
      ...CHANGE,
      ...JSON_BODY,
      ...(revision !== undefined && { "If-Match": `"${String(revision)}"` }),
    },
    body: JSON.stringify(content),
  };
}

function asDelete(revision: number): RequestInit {
  return {
    method: "DELETE",
    headers: { ...CHANGE, "If-Match": `"${String(revision)}"` },
  };
}

function asPatch(change: object, revision: number): RequestInit {
  return {
    method: "PATCH",
    headers: {
      ...CHANGE,
      ...JSON_BODY,
      "If-Match": `"${String(revision)}"`,
    },
    body: JSON.stringify(change),
  };
}

/** All addresses that accept a POST. A wrong one does not compile. */
type PostPath = {
  [Path in keyof paths]: paths[Path] extends { post: unknown } ? Path : never;
}[keyof paths];

/**
 * Sends a change to the program. Returns the status code, or null if nothing answered.
 * Decide by the code, never by the text of the answer.
 */
export async function sendChange(
  path: PostPath,
  revision?: number,
): Promise<number | null> {
  try {
    const answer = await fetch(`/api/v1${path}`, {
      method: "POST",
      headers:
        revision === undefined
          ? CHANGE
          : { ...CHANGE, "If-Match": `"${String(revision)}"` },
    });
    return answer.status;
  } catch {
    return null;
  }
}
