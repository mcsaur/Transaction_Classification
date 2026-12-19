import { QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import { vi } from "vitest";

import { App } from "@/app";
import type { Account, NewAccount, Preferences } from "@/lib/api";
import { createQueryClient } from "@/lib/query-client";

/** Plays the program for the page. Its answers follow the API Specification. */
export class FakeProgram {
  saved: Preferences = { theme: "harbor", color_mode: "system", revision: 1 };
  /** Every change that the page sent, in this order. */
  changes: { change: unknown; revision: string | null }[] = [];
  quits: RequestInit[] = [];
  accounts: Account[] = [];
  /** Replaces the normal answer to a change or to Quit. */
  onChange: (() => Promise<Response>) | null = null;
  onQuit = () => Promise.resolve(new Response(null, { status: 204 }));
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
        return this.onQuit();
      default:
        if (request.startsWith("PATCH /api/v1/accounts/"))
          return this.changeAccount(path.split("/").at(-1), init);
        throw new Error(`The page must not ask for ${request}`);
    }
  });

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
