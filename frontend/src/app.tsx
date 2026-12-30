import { useEffect, useRef, useState } from "react";

import { QuitButton } from "@/components/quit-button";
import { SetupMenu } from "@/components/setup-menu";
import { StepsMenu } from "@/components/steps-menu";
import { StoppedPage } from "@/components/stopped-page";
import { useAppearance } from "@/lib/appearance";
import { createExportKeeper, ExportKeeperContext } from "@/lib/export";
import { useNoFileInstead } from "@/lib/file-drop";
import {
  useBudgetPage,
  useCurrentPage,
  useLayoutFileId,
  useTargetPage,
  type BudgetPageName,
  type PageName,
} from "@/lib/navigation";
import { createPlaceKeeper, PlaceKeeperContext } from "@/lib/review-place";
import { useSession } from "@/lib/session";
import { applyAppearance } from "@/lib/theme";
import { AccountsPage } from "@/pages/accounts-page";
import { BudgetCategoriesPage } from "@/pages/budget-categories-page";
import { BudgetPage } from "@/pages/budget-page";
import { BudgetPayeesPage } from "@/pages/budget-payees-page";
import { BudgetReplayPage } from "@/pages/budget-replay-page";
import { CategoriesPage } from "@/pages/categories-page";
import { ExportPage } from "@/pages/export-page";
import { HistoryMappingPage } from "@/pages/history-mapping-page";
import { MappingPage } from "@/pages/mapping-page";
import { PayeesPage } from "@/pages/payees-page";
import { ReviewPage } from "@/pages/review-page";
import { SettingsPage } from "@/pages/settings-page";
import { StartPage } from "@/pages/start-page";
import { TargetPage } from "@/pages/target-page";

const CONTENT: Record<PageName, () => React.ReactNode> = {
  Start: StartPage,
  Review: ReviewPage,
  Export: ExportPage,
  Accounts: AccountsPage,
  Payees: PayeesPage,
  Categories: CategoriesPage,
  Settings: SettingsPage,
};

const BUDGET_CONTENT: Record<BudgetPageName, () => React.ReactNode> = {
  "Learn from a budget": BudgetPage,
  "Category names of your budget": BudgetCategoriesPage,
  "Payees of your budget": BudgetPayeesPage,
  "Test with your past": BudgetReplayPage,
  "Describe the export of your budget": HistoryMappingPage,
};

export function App() {
  const [stopped, setStopped] = useState(false);
  const appearance = useAppearance();
  useNoFileInstead();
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
  const layoutOf = useLayoutFileId();
  const budgetPage = useBudgetPage();
  const target = useTargetPage();
  const title = target
    ? `${target.isCopy ? "Copy" : "Change"} a budget program`
    : layoutOf === null
      ? (budgetPage ?? page)
      : "Describe a bank layout";
  const heading = useRef<HTMLHeadingElement>(null);
  const shown = useRef(title);
  const [keeper] = useState(createPlaceKeeper);
  const [exportKeeper] = useState(createExportKeeper);

  useEffect(() => {
    document.title = `${title} - Transaction Classification`;
    if (shown.current === title) return;
    // Screen readers read the heading of the new page, and Tab continues in its content.
    shown.current = title;
    heading.current?.focus();
  }, [title]);

  const Content = budgetPage ? BUDGET_CONTENT[budgetPage] : CONTENT[page];
  return (
    <div className="mx-auto max-w-page px-6 py-8">
      <header className="flex flex-col gap-4 border-b pb-6">
        <div className="flex flex-wrap items-start gap-x-6 gap-y-2">
          <p className="mr-auto py-2 text-lg font-semibold">
            Transaction Classification
          </p>
          <SetupMenu current={page} />
          <QuitButton onStopped={onStopped} />
        </div>
        <StepsMenu current={page} />
      </header>
      <main className="flex flex-col gap-6 py-8">
        <h1
          ref={heading}
          tabIndex={-1}
          className="text-3xl font-semibold outline-none"
        >
          {title === "Start" ? <StartHeading /> : title}
        </h1>
        <PlaceKeeperContext value={keeper}>
          <ExportKeeperContext value={exportKeeper}>
            {target ? (
              <TargetPage target={target} />
            ) : layoutOf === null ? (
              <Content />
            ) : (
              <MappingPage fileId={layoutOf} />
            )}
          </ExportKeeperContext>
        </PlaceKeeperContext>
      </main>
    </div>
  );
}

/** Says what the page is about. The menu and the browser tab still call it Start. */
function StartHeading() {
  const { data: session } = useSession();
  return session?.files.length === 0
    ? "Open your bank files"
    : "Your bank files";
}
