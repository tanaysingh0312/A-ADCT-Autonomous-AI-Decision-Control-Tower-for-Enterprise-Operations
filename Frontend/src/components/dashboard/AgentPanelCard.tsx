import { cn } from "@/lib/utils";
import { LucideIcon, Loader2 } from "lucide-react";

interface AgentPanelCardProps {
  name: string;
  icon: LucideIcon;
  metric: string;
  value: number | string | null;
  color: "info" | "destructive" | "warning" | "success";
  isLoading?: boolean;
}

const colorStyles = {
  info: {
    bg: "from-info/10 to-transparent",
    border: "border-info/20",
    text: "text-info",
    bar: "bg-info",
  },
  destructive: {
    bg: "from-destructive/10 to-transparent",
    border: "border-destructive/20",
    text: "text-destructive",
    bar: "bg-destructive",
  },
  warning: {
    bg: "from-warning/10 to-transparent",
    border: "border-warning/20",
    text: "text-warning",
    bar: "bg-warning",
  },
  success: {
    bg: "from-success/10 to-transparent",
    border: "border-success/20",
    text: "text-success",
    bar: "bg-success",
  },
};

export function AgentPanelCard({
  name,
  icon: Icon,
  metric,
  value,
  color,
  isLoading,
}: AgentPanelCardProps) {
  const s = colorStyles[color];
  const numValue = typeof value === "number" ? value : 0;

  return (
    <div className={cn("glass-card p-3.5 border", s.border, "hover-lift")}>
      <div className={cn("absolute inset-0 rounded-lg bg-gradient-to-br opacity-50 pointer-events-none", s.bg)} />
      <div className="relative z-10">
        <div className="flex items-center gap-2 mb-2">
          <Icon className={cn("h-4 w-4", s.text)} />
          <span className="text-xs font-semibold text-foreground">{name}</span>
        </div>
        <div className="text-[10px] uppercase tracking-widest text-muted-foreground mb-1">
          {metric}
        </div>
        {isLoading ? (
          <Loader2 className="h-4 w-4 animate-spin text-muted-foreground" />
        ) : (
          <>
            <div className={cn("font-mono text-xl font-bold", s.text)}>
              {value != null ? (typeof value === "number" ? `${(value * 100).toFixed(0)}%` : value) : "—"}
            </div>
            {typeof value === "number" && (
              <div className="mt-2 h-1.5 rounded-full bg-muted overflow-hidden">
                <div
                  className={cn("h-full rounded-full transition-all duration-700", s.bar)}
                  style={{ width: `${Math.min(numValue * 100, 100)}%` }}
                />
              </div>
            )}
          </>
        )}
      </div>
    </div>
  );
}
