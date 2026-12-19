import { useEffect, useRef, useState } from "react";

import { MainMenu } from "@/components/main-menu";
import { QuitButton } from "@/components/quit-button";
import { StoppedPage } from "@/components/stopped-page";
import { useAppearance } from "@/lib/appearance";
import { useCurrentPage, type PageName } from "@/lib/navigation";
import { applyAppearance } from "@/lib/theme";
import { AccountsPage } from "@/pages/accounts-page";
import { SettingsPage } from "@/pages/settings-page";
import { StartPage } from "@/pages/start-page";

const CONTENT: Record<PageName, () => React.ReactNode> = {
  Start: StartPage,
  Accounts: AccountsPage,
  Settings: SettingsPage,
};

export function App() {
  const [stopped, setStopped] = useState(false);
  const appearance = useAppearance();
  useEffect(() => {
    applyAppearance(appearance);
  }, [appearance]);

  if (stopped) return <StoppedPage />;
  return (
    <OpenPage
      onStopped={() => {
        setStopped(true);
      }}
    />
  );
}

function OpenPage({ onStopped }: { onStopped: () => void }) {
  const page = useCurrentPage();
  const heading = useRef<HTMLHeadingElement>(null);
  const shown = useRef(page);

  useEffect(() => {
    document.title = `${page} - Transaction Classification`;
    if (shown.current === page) return;
    // Screen readers read the heading of the new page, and Tab continues in its content.
    shown.current = page;
    heading.current?.focus();
  }, [page]);

  const Content = CONTENT[page];
  return (
    <div className="mx-auto max-w-2xl px-6 py-8">
      <header className="flex flex-col gap-4 border-b pb-2">
        <div className="flex items-start justify-between gap-6">
          <p className="py-2 text-lg font-semibold">
            Transaction Classification
          </p>
          <QuitButton onStopped={onStopped} />
        </div>
        <MainMenu current={page} />
      </header>
      <main className="flex flex-col gap-6 py-8">
        <h1
          ref={heading}
          tabIndex={-1}
          className="text-3xl font-semibold outline-none"
        >
          {page}
        </h1>
        <Content />
      </main>
    </div>
  );
}
