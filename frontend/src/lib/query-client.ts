import { QueryClient } from "@tanstack/react-query";

/** Keeps what the program answered, so that all parts of the page show the same. */
export function createQueryClient(): QueryClient {
  // "always": the program is on this computer, so it also answers without the internet.
  // No retries: it answers at once or not at all.
  const everyRequest = { networkMode: "always", retry: false } as const;
  return new QueryClient({
    defaultOptions: { queries: everyRequest, mutations: everyRequest },
  });
}
