import { Button } from "@/components/ui/button";
import type { StarterCategory } from "@/lib/api";
import { KIND_NAMES } from "@/lib/categories";

interface StarterListProps {
  list: StarterCategory[];
  isBusy: boolean;
  onAdd: () => void;
}

/** Offers the list that comes with the program, and shows it before anything is saved. */
export function StarterList({ list, isBusy, onAdd }: StarterListProps) {
  const total = list.reduce(
    (sum, { children }) => sum + 1 + children.length,
    0,
  );
  return (
    <section
      aria-labelledby="starter-list"
      className="flex flex-col items-start gap-4 rounded-lg border bg-card p-6"
    >
      <h2 id="starter-list" className="text-xl font-semibold">
        Starter list
      </h2>
      <p>
        You can start with {total.toLocaleString("en")} common categories. You
        can change, archive and delete them afterwards. The list can only be
        added while you have no categories.
      </p>
      <details className="w-full">
        <summary className="cursor-pointer rounded-md py-2 text-sm font-medium outline-none focus-visible:ring-3 focus-visible:ring-ring">
          Show the list
        </summary>
        <ul className="flex flex-col gap-2 pt-2 text-sm">
          {list.map(({ name, kind, children }) => (
            <li key={name}>
              <span className="font-medium">{name}</span>
              {kind !== "expense" && ` (${KIND_NAMES[kind]})`}
              {children.length > 0 &&
                `: ${children.map((child) => child.name).join(", ")}`}
            </li>
          ))}
        </ul>
      </details>
      <Button disabled={isBusy} focusableWhenDisabled onClick={onAdd}>
        Add the starter list
      </Button>
    </section>
  );
}
