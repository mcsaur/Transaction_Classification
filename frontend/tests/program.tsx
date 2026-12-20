import { QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import { vi } from "vitest";

import { App } from "@/app";
import type {
  Account,
  FileRows,
  NewAccount,
  OpenFile,
  Preferences,
  Session,
} from "@/lib/api";
import { createQueryClient } from "@/lib/query-client";

/** Plays the program for the page. Its answers follow the API Specification. */
export class FakeProgram {
  saved: Preferences = { theme: "harbor", color_mode: "system", revision: 1 };
  /** Every change that the page sent, in this order. */
  changes: { change: unknown; revision: string | null }[] = [];
  quits: RequestInit[] = [];
  /** Every change of an open file that the page sent, in this order. */
  fileChanges: unknown[] = [];
  accounts: Account[] = [];
  session: Session = { revision: 1, files: [], accounts: [] };
  /** What the program reads in every file, once it has an account. */
  reading: NonNullable<OpenFile["reading"]> = {
    totals: {
      currency_code: "CAD",
      transactions: 1,
      money_in: "0.00",
      money_out: "-3.50",
    },
    already_open: 0,
    skipped: 0,
    invalid: 0,
    first_date: "2026-10-02",
    last_date: "2026-10-05",
  };
  rows: FileRows = { first_transactions: [], skipped: [], invalid: [] };
  /** The headers and bodies of the opened files. */
  uploads: { name: string | null; type: string | null; body: unknown }[] = [];
  /** Replaces the normal answer to opening a file. */
  onOpen: ((name: string) => Response | null) | null = null;
  /** Replaces the normal answer to a change or to Quit. */
  onChange: (() => Promise<Response>) | null = null;
  onQuit = (init: RequestInit) => {
    const agreed = new Headers(init.headers).get("If-Match");
    if (this.session.files.length > 0 && agreed !== this.revision())
      return Promise.resolve(
        agreed === null
          ? refuse(409, "FILES_ARE_OPEN")
          : refuse(412, "OLD_REVISION"),
      );
    return Promise.resolve(new Response(null, { status: 204 }));
  };
  onReadSession = () => Promise.resolve(Response.json(this.session));
  onReadAccounts = () => Promise.resolve(Response.json(this.accounts));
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
      case "POST /api/v1/quit":
        this.quits.push(init ?? {});
        return this.onQuit(init ?? {});
      case "GET /api/v1/session":
        return this.onReadSession();
      case "POST /api/v1/session/files":
        return this.openFile(init);
      case "DELETE /api/v1/session":
        return this.changeSession(init, () => []);
      default:
        if (request.startsWith("PATCH /api/v1/accounts/"))
          return this.changeAccount(path.split("/").at(-1), init);
        if (path.startsWith("/api/v1/session/files/"))
          return this.oneFile(path.split("/").at(-1) ?? "", init);
        throw new Error(`The page must not ask for ${request}`);
    }
  });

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
    const layout = this.session.files
      .find((file) => file.id === id)
      ?.layout_choices.find((one) => one.key === change.profile_key);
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
  ): Response {
    const headers = new Headers(init?.headers);
    const refused = this.refused(headers);
    if (refused) return refused;
    if (headers.get("If-Match") !== this.revision())
      return refuse(412, "OLD_REVISION");
    return this.newSession(change(this.session.files));
  }

  private newSession(files: OpenFile[]): Response {
    const used = new Set(files.flatMap((file) => file.account_id ?? []));
    this.session = {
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
    const { change, revision, refused } = this.receive<Account>(init);
    if (refused) return refused;
    const old = this.accounts.find((account) => account.id === id);
    if (!old) return refuse(404, "NOT_FOUND");
    if (revision !== `"${String(old.revision)}"`)
      return refuse(412, "OLD_REVISION");
    const account = { ...old, ...change, revision: old.revision + 1 };
    this.accounts = this.accounts.map((one) => (one === old ? account : one));
    return Response.json(account);
  }

  private receive<Content>(init?: RequestInit) {
    const headers = new Headers(init?.headers);
    const change = JSON.parse(init?.body as string) as Partial<Content>;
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

export function newFile(id: string, name: string): OpenFile {
  return {
    id,
    name,
    profile_key: "example-bank-csv",
    profile_name: "Example Bank",
    layout_choices: [],
    account_id: null,
    also_open_for: [],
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

export function refuse(status: number, code: string): Response {
  return Response.json({ status, code }, { status });
}

/** Opens the page as the program sends it: the saved colors are already in it. */
export function openPage(program: FakeProgram, address = "#/") {
  vi.stubGlobal("fetch", program.fetch);
  window.location.hash = address;
  document.documentElement.dataset.theme = program.saved.theme;
  document.documentElement.dataset.mode = program.saved.color_mode;
  return render(
    <QueryClientProvider client={createQueryClient()}>
      <App />
    </QueryClientProvider>,
  );
}
