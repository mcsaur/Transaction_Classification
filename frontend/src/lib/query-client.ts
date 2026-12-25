import { QueryClient } from "@tanstack/react-query";

import { KEPT_DESCRIPTION } from "@/lib/kept-description";

/** Keeps what the program answered, so that all parts of the page show the same. */
export function createQueryClient(): QueryClient {
  // "always": the program is on this computer, so it also answers without the internet.
  // No retries: it answers at once or not at all.
  const everyRequest = { networkMode: "always", retry: false } as const;
  const client = new QueryClient({
    defaultOptions: { queries: everyRequest, mutations: everyRequest },
  });
  // Until the export is closed or its layout is saved, not only for some minutes.
  client.setQueryDefaults([KEPT_DESCRIPTION], { gcTime: Infinity });
  return client;
}
