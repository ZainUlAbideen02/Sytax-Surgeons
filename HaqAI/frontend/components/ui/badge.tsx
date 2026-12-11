import * as React from "react";
import { cva, type VariantProps } from "class-variance-authority";
import { cn } from "@/lib/utils";

const badgeVariants = cva(
  "inline-flex items-center rounded-full border px-2.5 py-0.5 text-xs font-semibold transition-colors",
  {
    variants: {
      variant: {
        default: "border-transparent bg-[#0f766e] text-white",
        secondary: "border-[#b9d6d1] bg-[#e7f5f3] text-[#0f766e]",
        outline: "border-[#d9e8e5] text-[#52606d] bg-white",
        warning: "border-amber-300 bg-amber-50 text-amber-900",
        destructive: "border-red-300 bg-red-50 text-red-800",
        success: "border-emerald-300 bg-emerald-50 text-emerald-800",
      },
    },
    defaultVariants: {
      variant: "secondary",
    },
  }
);

export interface BadgeProps
  extends React.HTMLAttributes<HTMLDivElement>,
    VariantProps<typeof badgeVariants> {}

function Badge({ className, variant, ...props }: BadgeProps) {
  return <div className={cn(badgeVariants({ variant }), className)} {...props} />;
}

export { Badge, badgeVariants };
