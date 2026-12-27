import { useId, type ReactNode } from "react";

interface FieldProps {
  /** Only needed to find the input later, for example to move the focus to it. */
  id?: string;
  label: string;
  hint?: string | undefined;
  /** Stands out more than the hint, but nothing is wrong. */
  note?: string | undefined;
  error: string | undefined;
  /** Draws the input. It must get all of these properties. */
  children: (input: {
    id: string;
    className: string;
    "aria-invalid": boolean;
    "aria-describedby": string;
  }) => ReactNode;
}

/** An input with its label, a hint and what is wrong with the value. */
export function Field({
  id: givenId,
  label,
  hint,
  note,
  error,
  children,
}: FieldProps) {
  const ownId = useId();
  const id = givenId ?? ownId;
  return (
    <div className="flex max-w-reading flex-col gap-1.5">
      <label htmlFor={id} className="text-sm font-medium">
        {label}
      </label>
      {children({
        id,
        className:
          "h-11 w-full rounded-md border border-input bg-background px-3 outline-none focus-visible:ring-3 focus-visible:ring-ring aria-invalid:border-error",
        "aria-invalid": error !== undefined,
        "aria-describedby": `${id}-hint ${id}-note ${id}-error`,
      })}
      <p id={`${id}-hint`} className="text-sm text-muted-foreground">
        {hint}
      </p>
      {note && (
        <p id={`${id}-note`} className="text-sm font-medium break-words">
          {note}
        </p>
      )}
      <p id={`${id}-error`} className="text-sm font-medium text-error">
        {error}
      </p>
    </div>
  );
}
