import { Button } from "@/components/ui/button";
import type { Target } from "@/lib/api";
import { isOutdated, type useSaveExport } from "@/lib/export";
import { count } from "@/lib/session";

/** The button that saves the file, with what to do before the import. */
export function SaveFile({
  target,
  isBusy,
  onSave,
}: {
  target: Target;
  isBusy: boolean;
  onSave: () => void;
}) {
  return (
    <section aria-labelledby="save" className="flex flex-col gap-3 text-sm">
      <h2 id="save" className="text-xl font-semibold">
        Save the file
      </h2>
      {target.format === "qif" && (
        <p>
          Create your accounts in your budget program first. New ones would be
          added as bank accounts.
        </p>
      )}
      <div>
        <Button aria-disabled={isBusy} onClick={onSave}>
          Save the file
        </Button>
      </div>
    </section>
  );
}

/** Says what happened after the button. It names the file, so it stays true later. */
export function SavedFile({
  save: { data: file, error, isPending, variables },
  targets,
}: {
  save: ReturnType<typeof useSaveExport>;
  targets: Target[];
}) {
  const target = targets.find(
    (one) => one.key === variables?.wanted.target_profile,
  );
  return (
    <div role="status" className="flex flex-col gap-3 text-sm">
      {isPending && <p>Writing the file …</p>}
      {error && (
        <p className="rounded-md bg-review-background p-3 text-review">
          {isOutdated(error)
            ? "Something has changed since the check, so no file was saved. The check above is new. Look at it again, then save the file."
            : "No file was saved. The program may have stopped."}
        </p>
      )}
      {file && (
        <div className="flex flex-col gap-2 rounded-md bg-ready-background p-3 text-ready">
          <p className="break-words">
            Your browser saves the file as{" "}
            <strong className="font-medium">{file.name}</strong>.
          </p>
          {target?.hints.saved_file && <p>{target.hints.saved_file}</p>}
          <p>
            Compare after the import: the file has{" "}
            {count(file.entries, "entry", "entries")}
            {file.transfers > 0 &&
              `, and ${count(file.transfers, "of them is a transfer", "of them are transfers")} between your accounts`}
            .
          </p>
          <p>
            Delete the file after the import. It contains your transactions, and
            this program keeps no copy.
          </p>
        </div>
      )}
    </div>
  );
}
