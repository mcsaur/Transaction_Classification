import { afterEach, expect, test, vi } from "vitest";

import { sendChange } from "@/lib/api";

afterEach(() => {
  vi.unstubAllGlobals();
});

test("only addresses from the contract compile", async () => {
  vi.stubGlobal(
    "fetch",
    vi.fn<typeof fetch>().mockResolvedValue(new Response()),
  );

  // "npm run build" checks the types here. It fails if one of these lines becomes valid.
  // @ts-expect-error - there is no such address
  await sendChange("/unknown");
  // @ts-expect-error - this address exists, but not with POST
  await sendChange("/preferences");

  expect(fetch).toHaveBeenCalledTimes(2);
});
