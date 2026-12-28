import * as React from "react";
import { Slot } from "@radix-ui/react-slot";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";

const buttonVariants = cva(
  "inline-flex items-center justify-center whitespace-nowrap rounded-full border text-sm font-bold tracking-[0.032em] transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-black focus-visible:ring-offset-2 disabled:pointer-events-none disabled:opacity-50",
  {
    variants: {
      variant: {
        default:
          "border-black bg-[#000000] text-[#ffffff] hover:bg-[#222222]",
        destructive:
          "border-black bg-[#fb4903] text-[#000000] hover:bg-[#fb4903]/90",
        outline:
          "border-black bg-[#ffffff] text-[#000000] hover:bg-[#e9e9e9]",
        secondary:
          "border-black bg-[#e9e9e9] text-[#000000] hover:bg-[#dceeff]",
        ghost:
          "border-transparent bg-transparent text-[#000000] hover:bg-[#e9e9e9]",
        link:
          "border-transparent text-[#000000] underline-offset-4 hover:underline",
      },
      size: {
        default: "min-h-[44px] px-5 py-2",
        sm: "min-h-[44px] rounded-full px-4 text-xs",
        lg: "min-h-[48px] rounded-full px-8 text-sm",
        icon: "h-11 w-11 min-h-[44px] min-w-[44px] rounded-full",
      },
    },
    defaultVariants: {
      variant: "default",
      size: "default",
    },
  }
);

export interface ButtonProps
  extends React.ButtonHTMLAttributes<HTMLButtonElement>,
    VariantProps<typeof buttonVariants> {
  asChild?: boolean;
}

const Button = React.forwardRef<HTMLButtonElement, ButtonProps>(
  ({ className, variant, size, asChild = false, ...props }, ref) => {
    const Comp = asChild ? Slot : "button";
    return (
      <Comp
        className={cn(buttonVariants({ variant, size, className }))}
        ref={ref}
        {...props}
      />
    );
  }
);
Button.displayName = "Button";

export { Button, buttonVariants };
