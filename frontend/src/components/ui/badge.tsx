import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";

const badgeVariants = cva(
  "inline-flex items-center rounded-full border border-black px-2.5 py-1 text-xs font-bold leading-none transition-colors focus:outline-none focus:ring-2 focus:ring-black focus:ring-offset-2",
  {
    variants: {
      variant: {
        default: "bg-[#000000] text-[#ffffff]",
        secondary: "bg-[#e9e9e9] text-[#000000]",
        destructive: "bg-[#fb4903] text-[#000000]",
        outline: "bg-[#ffffff] text-[#000000]",
        success: "bg-[#ffd731] text-[#000000]",
        warning: "bg-[#ffd731] text-[#000000]",
      },
    },
    defaultVariants: {
      variant: "default",
    },
  }
);

export interface BadgeProps
  extends React.HTMLAttributes<HTMLDivElement>,
    VariantProps<typeof badgeVariants> {}

function Badge({ className, variant, ...props }: BadgeProps) {
  return (
    <div className={cn(badgeVariants({ variant }), className)} {...props} />
  );
}

export { Badge, badgeVariants };
