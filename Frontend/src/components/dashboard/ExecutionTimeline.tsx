import { cn } from "@/lib/utils";
import { CheckCircle, XCircle, Clock, Zap } from "lucide-react";

interface TimelineItem {
  id: string;
  action: string;
  status: "success" | "failed" | "pending";
  timestamp: string;
}

interface ExecutionTimelineProps {
  items: TimelineItem[];
}

const statusConfig = {
  success: { icon: CheckCircle, color: "text-success", dot: "bg-success" },
  failed: { icon: XCircle, color: "text-destructive", dot: "bg-destructive" },
  pending: { icon: Clock, color: "text-warning", dot: "bg-warning" },
};

export function ExecutionTimeline({ items }: ExecutionTimelineProps) {
  if (items.length === 0) {
    return (
      <div className="flex flex-col items-center justify-center py-8 text-muted-foreground">
        <Zap className="h-6 w-6 mb-2 opacity-40" />
        <p className="text-xs font-mono">No recent executions</p>
      </div>
    );
  }

  return (
    <div className="space-y-0">
      {items.map((item, i) => {
        const cfg = statusConfig[item.status];
        const Icon = cfg.icon;
        return (
          <div key={item.id} className="flex gap-3 group">
            <div className="flex flex-col items-center">
              <div className={cn("h-2 w-2 rounded-full mt-2", cfg.dot)} />
              {i < items.length - 1 && (
                <div className="w-px flex-1 bg-border min-h-[24px]" />
              )}
            </div>
            <div className="pb-4 flex-1 min-w-0">
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs font-medium text-foreground truncate">{item.action}</span>
                <Icon className={cn("h-3.5 w-3.5 shrink-0", cfg.color)} />
              </div>
              <span className="text-[10px] font-mono text-muted-foreground">{item.timestamp}</span>
            </div>
          </div>
        );
      })}
    </div>
  );
}
