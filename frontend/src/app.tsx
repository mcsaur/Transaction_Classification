import { useState } from "react";

import { AppearancePicker } from "@/components/appearance-picker";
import { QuitButton } from "@/components/quit-button";
import { StoppedPage } from "@/components/stopped-page";

export function App() {
  const [stopped, setStopped] = useState(false);
  if (stopped) return <StoppedPage />;

  return (
    <main className="mx-auto flex max-w-2xl flex-col gap-8 px-6 py-12">
      <header className="flex items-start justify-between gap-6">
        <div>
          <h1 className="text-3xl font-semibold">Transaction Classification</h1>
          <p className="mt-2 text-muted-foreground">
            The project is set up. The program itself comes next.
          </p>
        </div>
        <QuitButton
          onStopped={() => {
            setStopped(true);
          }}
        />
      </header>
      <section
        aria-labelledby="appearance"
        className="rounded-lg border bg-card p-6"
      >
        <h2 id="appearance" className="mb-5 text-xl font-semibold">
          Appearance
        </h2>
        <AppearancePicker />
      </section>
    </main>
  );
}
