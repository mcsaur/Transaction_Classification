import { queryOptions, useQuery } from "@tanstack/react-query";

import { getRules } from "@/lib/api";

const saved = queryOptions({ queryKey: ["rules"], queryFn: getRules });

/** Returns the rules of the user, in the order in which they win. */
export function useRules() {
  return useQuery(saved);
}
