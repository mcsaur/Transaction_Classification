import { useId, type ReactNode } from "react";

interface FieldProps {
  label: string;
  hint?: string | undefined;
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
export function Field({ label, hint, error, children }: FieldProps) {
  const id = useId();
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor={id} className="text-sm font-medium">
        {label}
      </label>
      {children({
        id,
        className:
          "h-11 w-full rounded-md border border-input bg-background px-3 outline-none focus-visible:ring-3 focus-visible:ring-ring aria-invalid:border-error",
        "aria-invalid": error !== undefined,
        "aria-describedby": `${id}-hint ${id}-error`,
      })}
      <p id={`${id}-hint`} className="text-sm text-muted-foreground">
        {hint}
      </p>
      <p id={`${id}-error`} className="text-sm font-medium text-error">
        {error}
      </p>
    </div>
  );
}
