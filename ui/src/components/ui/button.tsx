import { Slot } from "@radix-ui/react-slot";
import { cva, type VariantProps } from "class-variance-authority";
import type { ButtonHTMLAttributes, Ref } from "react";
import { cn } from "@/lib/utils";

/**
 * shadcn/ui Button, restyled to the HeliOS tokens. No grey shadows. Every
 * button scales to 0.97 while pressed (`motion-press`); primary buttons also
 * lift with the brand glow on hover (`motion-glow`, the one glow allowed
 * outside the hero moments). Both live in theme/tokens.css.
 */
export const buttonVariants = cva(
  "motion-press inline-flex shrink-0 cursor-pointer items-center justify-center gap-2 whitespace-nowrap rounded-chip border font-sans font-semibold disabled:cursor-not-allowed disabled:opacity-45 [&_svg]:shrink-0",
  {
    variants: {
      variant: {
        primary: "motion-glow border-sun-gold bg-sun-gold text-bg-0 hover:bg-sun-gold/90",
        secondary: "border-line bg-bg-2 text-text hover:border-text-dim/60",
        ghost: "border-transparent bg-transparent text-text-dim hover:bg-bg-2 hover:text-text",
        danger: "border-danger/60 bg-danger/10 text-danger hover:bg-danger/20",
        approve: "border-violet/70 bg-violet/15 text-text hover:bg-violet/25",
      },
      size: {
        sm: "h-8 px-3 text-sm",
        md: "h-10 px-4 text-base",
        lg: "h-12 px-6 text-base",
      },
    },
    defaultVariants: { variant: "secondary", size: "md" },
  },
);

export interface ButtonProps
  extends ButtonHTMLAttributes<HTMLButtonElement>,
    VariantProps<typeof buttonVariants> {
  asChild?: boolean;
  ref?: Ref<HTMLButtonElement>;
}

export function Button({ className, variant, size, asChild = false, ...props }: ButtonProps) {
  const Comp = asChild ? Slot : "button";
  return (
    <Comp
      className={cn(buttonVariants({ variant, size }), className)}
      {...(asChild ? {} : { type: props.type ?? "button" })}
      {...props}
    />
  );
}
