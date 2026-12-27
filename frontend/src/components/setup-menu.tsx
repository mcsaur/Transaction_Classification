import { SETUP, type PageName } from "@/lib/navigation";
import { cn } from "@/lib/utils";

/** The pages for what is saved. They are needed less often than the steps. */
export function SetupMenu({ current }: { current: PageName }) {
  return (
    <nav aria-label="Setup">
      <ul className="flex flex-wrap gap-1">
        {SETUP.map(({ name, address }) => (
          <li key={name}>
            <a
              href={address}
              aria-current={name === current ? "page" : undefined}
              className={cn(
                "flex h-11 items-center border-b-2 border-transparent px-3 text-sm font-medium outline-none hover:bg-accent focus-visible:ring-3 focus-visible:ring-ring",
                // A line as well, because color is never the only signal.
                name === current && "border-primary text-primary",
              )}
            >
              {name}
            </a>
          </li>
        ))}
      </ul>
    </nav>
  );
}
