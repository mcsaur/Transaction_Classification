import { QueryClientProvider } from "@tanstack/react-query";
import { render } from "@testing-library/react";
import { vi } from "vitest";

import { App } from "@/app";
import type { Preferences } from "@/lib/api";
import { createQueryClient } from "@/lib/query-client";

/** Plays the program for the page. Its answers follow the API Specification. */
export class FakeProgram {
  saved: Preferences = { theme: "harbor", color_mode: "system", revision: 1 };
  /** Every change that the page sent, in this order. */
  changes: { change: unknown; revision: string | null }[] = [];
  quits: RequestInit[] = [];
  /** Replaces the normal answer to a change or to Quit. */
  onChange: (() => Promise<Response>) | null = null;
  onQuit = () => Promise.resolve(new Response(null, { status: 204 }));
  onRead = () => Promise.resolve(Response.json(this.saved));

  fetch = vi.fn<typeof fetch>(async (input, init) => {
    const path = input instanceof Request ? input.url : String(input);
    const request = `${init?.method ?? "GET"} ${path}`;
    switch (request) {
      case "GET /api/v1/preferences":
        return this.onRead();
      case "PATCH /api/v1/preferences":
        return this.change(init);
      case "POST /api/v1/quit":
        this.quits.push(init ?? {});
        return this.onQuit();
      default:
        throw new Error(`The page must not ask for ${request}`);
    }
  });

  private async change(init?: RequestInit): Promise<Response> {
    const headers = new Headers(init?.headers);
    const change = JSON.parse(init?.body as string) as Partial<Preferences>;
    const revision = headers.get("If-Match");
    this.changes.push({ change, revision });
    if (headers.get("X-TC-Request") !== "1")
      return refuse(403, "NOT_FROM_THE_PAGE");
    if (this.onChange) return this.onChange();
    if (revision !== `"${String(this.saved.revision)}"`)
      return refuse(412, "OLD_REVISION");
    this.saved = {
      ...this.saved,
      ...change,
      revision: this.saved.revision + 1,
    };
    return Promise.resolve(Response.json(this.saved));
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
