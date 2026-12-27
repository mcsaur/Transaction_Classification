import { MutationCache, QueryClient } from "@tanstack/react-query";

import { KEPT_DESCRIPTION } from "@/lib/kept-description";

/** The scope of changes that bring the new state of the open files with their answer. */
export const SESSION_CHANGE = "session";

/** Keeps what the program answered, so that all parts of the page show the same. */
export function createQueryClient(): QueryClient {
  // "always": the program is on this computer, so it also answers without the internet.
  // No retries: it answers at once or not at all.
  const everyRequest = { networkMode: "always", retry: false } as const;
  const client = new QueryClient({
    // Every other change can concern open rows, also one of a payee, a category or a date. Then the
    // menu has old counts, and a change of the open files would be refused.
    mutationCache: new MutationCache({
      onSettled: (_data, _error, _what, _result, { options }) => {
        if (options.scope?.id !== SESSION_CHANGE)
          void client.invalidateQueries({ queryKey: ["session"] });
      },
    }),
    defaultOptions: { queries: everyRequest, mutations: everyRequest },
  });
  // Until the export is closed or its layout is saved, not only for some minutes.
  client.setQueryDefaults([KEPT_DESCRIPTION], { gcTime: Infinity });
  return client;
}
