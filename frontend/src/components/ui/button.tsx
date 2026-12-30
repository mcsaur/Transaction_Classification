// From shadcn/ui (MIT license, https://ui.shadcn.com), changed for this project:
// larger sizes, only the variants in use, and a border that is easy to see.
import { Button as ButtonPrimitive } from "@base-ui/react/button";
import { cva, type VariantProps } from "class-variance-authority";

import { cn } from "@/lib/utils";

const buttonVariants = cva(
  "inline-flex shrink-0 items-center justify-center rounded-md border border-transparent bg-clip-padding text-sm font-medium whitespace-nowrap transition-colors outline-none select-none focus-visible:ring-3 focus-visible:ring-ring focus-visible:ring-offset-2 focus-visible:ring-offset-background disabled:pointer-events-none data-disabled:opacity-50 [&_svg]:pointer-events-none [&_svg]:shrink-0 [&_svg:not([class*='size-'])]:size-4",
  {
    variants: {
      variant: {
        default: "bg-primary text-primary-foreground hover:bg-primary/90",
        outline: "border-input bg-card text-foreground hover:bg-accent",
      },
      size: {
        default: "h-11 gap-2 px-4",
        sm: "h-9 gap-1.5 px-3",
      },
    },
    defaultVariants: { variant: "default", size: "default" },
  },
);

export function Button({
  className,
  variant,
  size,
  ...props
}: ButtonPrimitive.Props & VariantProps<typeof buttonVariants>) {
  return (
    <ButtonPrimitive
      data-slot="button"
      className={cn(buttonVariants({ variant, size }), className)}
      {...props}
    />
  );
}

/** A link to another page of the program that looks like a button. */
export function LinkButton({
  href,
  variant,
  size,
  label,
  onClick,
  children,
}: {
  href: string;
  /** What screen readers say, if the text alone is not clear. */
  label?: string;
  /** Prepares the other page. */
  onClick?: () => void;
  children: React.ReactNode;
} & VariantProps<typeof buttonVariants>) {
  return (
    <a
      href={href}
      aria-label={label}
      onClick={onClick}
      className={cn(buttonVariants({ variant, size }), "self-start")}
    >
      {children}
    </a>
  );
}
