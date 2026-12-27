import { act, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, expect, test } from "vitest";

import { FakeProgram, openPage, refuse } from "./program";

const page = document.documentElement;
let program: FakeProgram;

beforeEach(() => {
  program = new FakeProgram();
});

function button(name: string) {
  return screen.getByRole("button", { name });
}

test("shows the saved colors", () => {
  program.saved = {
    theme: "evergreen",
    color_mode: "dark",
    preferred_target: null,
    revision: 7,
  };
  openPage(program, "#/settings");

  // At once, without waiting for the first answer.
  expect(button("Evergreen")).toBePressed();
  expect(button("Dark")).toBePressed();
  expect(page.dataset).toMatchObject({ theme: "evergreen", mode: "dark" });
});

test("changes the colors at once and saves only what was chosen", async () => {
  let answer: () => void = () => undefined;
  program.saved.color_mode = "dark";
  openPage(program, "#/settings");
  program.onChange = () =>
    new Promise((resolve) => {
      answer = () => {
        program.saved = {
          theme: "plum",
          color_mode: "dark",
          preferred_target: null,
          revision: 2,
        };
        resolve(Response.json(program.saved));
      };
    });

  await userEvent.click(button("Plum"));

  expect(page.dataset).toMatchObject({ theme: "plum", mode: "dark" });
  expect(button("Plum")).toBePressed();
  expect(button("Harbor")).not.toBePressed();
  await waitFor(() => {
    expect(program.changes).toEqual([
      { change: { theme: "plum" }, revision: '"1"' },
    ]);
  });
  await act(async () => {
    answer();
    await Promise.resolve();
  });
  expect(page.dataset).toMatchObject({ theme: "plum", mode: "dark" });
});

test("saves several quick choices one after the other", async () => {
  openPage(program, "#/settings");

  // Not one by one: all of them are made before the first one is saved.
  act(() => {
    for (const name of ["Plum", "Evergreen", "Dark"]) button(name).click();
  });

  await waitFor(() => {
    expect(page.dataset).toMatchObject({ theme: "evergreen", mode: "dark" });
  });
  await waitFor(() => {
    expect(program.saved).toEqual({
      theme: "evergreen",
      color_mode: "dark",
      preferred_target: null,
      revision: 4,
    });
  });
  expect(program.changes.map(({ revision }) => revision)).toEqual([
    '"1"',
    '"2"',
    '"3"',
  ]);
  expect(page.dataset).toMatchObject({ theme: "evergreen", mode: "dark" });
});

test("can be used with the keyboard only", async () => {
  openPage(program);

  await userEvent.tab(); // Quit
  await userEvent.tab(); // Start
  await userEvent.tab(); // Review
  await userEvent.tab(); // Export
  await userEvent.tab(); // Accounts
  await userEvent.tab(); // Payees
  await userEvent.tab(); // Categories
  await userEvent.tab(); // Settings
  await userEvent.keyboard("{Enter}");
  expect(
    await screen.findByRole("heading", { name: "Settings" }),
  ).toHaveFocus();
  await userEvent.tab(); // Harbor
  await userEvent.tab(); // Evergreen
  await userEvent.keyboard("{Enter}");

  expect(page.dataset.theme).toBe("evergreen");
  await waitFor(() => {
    expect(program.saved.theme).toBe("evergreen");
  });
});

test.each([
  ["does not answer", () => Promise.reject(new TypeError("Failed to fetch"))],
  [
    "Start the program again",
    () => Promise.resolve(refuse(401, "START_AGAIN")),
  ],
  [
    "window of the program",
    () => Promise.resolve(refuse(500, "UNEXPECTED_ERROR")),
  ],
  [
    "window of the program",
    () => Promise.resolve(new Response("plum saved", { status: 500 })),
  ],
])(
  "goes back to the saved colors and says why: %s",
  async (reason, onChange) => {
    program.saved.theme = "evergreen";
    program.onChange = onChange;
    openPage(program, "#/settings");

    await userEvent.click(button("Plum"));

    await waitFor(() => {
      expect(screen.getByText(/was not saved/)).toHaveTextContent(reason);
    });
    expect(screen.getByText(/was not saved/)).toHaveAttribute("role", "alert");
    expect(button("Evergreen")).toBePressed();
    expect(page.dataset.theme).toBe("evergreen");

    program.onChange = null;
    await userEvent.click(button("Plum"));
    await waitFor(() => {
      expect(program.saved.theme).toBe("plum");
    });
    expect(screen.queryByText(/was not saved/)).toBeNull();
  },
);

test("goes back even if the program never answered", async () => {
  program.saved.theme = "evergreen";
  program.onRead = () => Promise.reject(new TypeError("Failed to fetch"));
  openPage(program, "#/settings");
  await waitFor(() => {
    expect(program.fetch).toHaveBeenCalled();
  });
  let fail: () => void = () => undefined;
  program.onRead = () =>
    new Promise((_, reject) => {
      fail = () => {
        reject(new TypeError("Failed to fetch"));
      };
    });

  await userEvent.click(button("Plum"));
  await waitFor(() => {
    expect(page.dataset.theme).toBe("plum");
  });
  fail();

  await screen.findByText(/does not answer/);
  expect(page.dataset.theme).toBe("evergreen");
  expect(button("Evergreen")).toBePressed();
  expect(program.changes).toEqual([]);
});

test("ignores an older answer that arrives after a change", async () => {
  openPage(program, "#/settings");
  await waitFor(() => {
    expect(program.fetch).toHaveBeenCalled();
  });
  const old = Response.json(program.saved);
  let arrive: () => void = () => undefined;
  program.onRead = () =>
    new Promise((resolve) => {
      arrive = () => {
        resolve(old);
      };
    });
  window.dispatchEvent(new Event("visibilitychange")); // asks again
  await waitFor(() => {
    expect(program.fetch).toHaveBeenCalledTimes(2);
  });

  await userEvent.click(button("Plum"));
  await waitFor(() => {
    expect(program.saved.theme).toBe("plum");
  });
  await act(async () => {
    arrive();
    await new Promise((resolve) => setTimeout(resolve, 20));
  });

  expect(page.dataset.theme).toBe("plum");
  expect(button("Plum")).toBePressed();
});

test("shows what another tab saved, instead of overwriting it", async () => {
  openPage(program, "#/settings");
  await waitFor(() => {
    expect(program.fetch).toHaveBeenCalled();
  });
  program.saved = {
    theme: "evergreen",
    color_mode: "light",
    preferred_target: null,
    revision: 2,
  };

  await userEvent.click(button("Plum"));

  expect(await screen.findByText(/in another tab/)).toBeVisible();
  await waitFor(() => {
    expect(page.dataset).toMatchObject({ theme: "evergreen", mode: "light" });
  });
  expect(program.saved.theme).toBe("evergreen");

  await userEvent.click(button("Plum"));
  await waitFor(() => {
    expect(program.saved).toMatchObject({ theme: "plum", color_mode: "light" });
  });
});

test("follows another tab when the user comes back, on every page", async () => {
  openPage(program);
  await waitFor(() => {
    expect(program.fetch).toHaveBeenCalled();
  });
  program.saved = {
    theme: "plum",
    color_mode: "light",
    preferred_target: null,
    revision: 2,
  };

  window.dispatchEvent(new Event("visibilitychange"));

  await waitFor(() => {
    expect(page.dataset).toMatchObject({ theme: "plum", mode: "light" });
  });
});

test("works without the internet", async () => {
  openPage(program, "#/settings");
  window.dispatchEvent(new Event("offline"));
  try {
    await userEvent.click(button("Plum"));
    await waitFor(() => {
      expect(program.saved.theme).toBe("plum");
    });
  } finally {
    window.dispatchEvent(new Event("online"));
  }
});
