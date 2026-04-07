import { cn } from "@/lib/utils";
import { ReactNode } from "react";

interface GlassCardProps {
  children: ReactNode;
  className?: string;
  glow?: "primary" | "success" | "destructive" | "warning" | "info" | "none";
  hover?: boolean;
  neon?: boolean;
  variant?: "default" | "elevated" | "flat";
}

const glowMap = {
  primary: "glow-primary",
  success: "glow-success",
  destructive: "glow-destructive",
  warning: "glow-warning",
  info: "glow-info",
  none: "",
};

const variantMap = {
  default: "platform-card",
  elevated: "platform-card-elevated",
  flat: "bg-white border border-border rounded-xl",
};

const accentBorderMap = {
  primary: "platform-card-primary",
  success: "platform-card-success",
  destructive: "platform-card-destructive",
  warning: "platform-card-warning",
  info: "platform-card-info",
  none: "",
};

export function GlassCard({
  children,
  className,
  glow = "none",
  hover = true,
  neon = false,
  variant = "default",
}: GlassCardProps) {
  // If glow is set and variant is default, use accent border card
  const baseClass = glow !== "none"
    ? accentBorderMap[glow]
    : variantMap[variant];

  return (
    <div
      className={cn(
        baseClass,
        "p-4",
        glow !== "none" && glowMap[glow],
        hover && "hover-lift",
        neon && "neon-border",
        className
      )}
    >
      {children}
    </div>
  );
}
