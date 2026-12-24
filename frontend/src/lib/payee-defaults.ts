import { queryOptions, useQuery } from "@tanstack/react-query";

import { getPayeeDefaults } from "@/lib/api";
import { count } from "@/lib/session";

const saved = queryOptions({
  queryKey: ["payee-defaults"],
  queryFn: getPayeeDefaults,
});

/** Returns what the user chose with "always for this payee". */
export function usePayeeDefaults() {
  return useQuery(saved);
}

export function countChoices(number: number): string {
  return count(number, '"always" choice');
}
