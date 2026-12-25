import type { QueryClient } from "@tanstack/react-query";

import type { HistoryValues } from "@/lib/history-mapping";

/*
 * What the user has said about the columns of the open export. It is kept only in the memory of the
 * page, because the user may have to rename an account on another page before it can be saved.
 */

export const KEPT_DESCRIPTION = "history-description";

export function keptDescription(client: QueryClient, exportName: string) {
  return client.getQueryData<HistoryValues>([KEPT_DESCRIPTION, exportName]);
}

export function keepDescription(
  client: QueryClient,
  exportName: string,
  values: HistoryValues,
) {
  client.setQueryData([KEPT_DESCRIPTION, exportName], values);
}

export function forgetDescriptions(client: QueryClient) {
  client.removeQueries({ queryKey: [KEPT_DESCRIPTION] });
}
