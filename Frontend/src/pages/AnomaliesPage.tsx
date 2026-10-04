import { cn } from "@/lib/utils";
import { ShieldCheck } from "lucide-react";
import { GlassCard } from "@/components/dashboard/GlassCard";
import { LoadingState } from "@/components/dashboard/LoadingState";
import { ErrorState } from "@/components/dashboard/ErrorState";
import { useAnomalyStatus } from "@/hooks/use-api";

export default function AnomaliesPage() {
  const { data, isLoading, isError, error } = useAnomalyStatus(3000);
  const anomalies = data?.anomalies ?? (Array.isArray(data) ? data : []);

  return (
    <div className="max-w-[1200px] mx-auto space-y-5">
      <div>
        <h1 className="text-xl font-bold text-foreground">Anomalies</h1>
        <p className="text-xs text-muted-foreground mt-0.5">Detected anomalies across services</p>
      </div>

      {isLoading && <LoadingState />}
      {isError && <ErrorState message={error?.message} />}

      {!isLoading && !isError && (
        <GlassCard hover={false} className="overflow-hidden p-0">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-border/50">
                <th className="text-left p-4 text-[10px] uppercase tracking-[0.15em] text-muted-foreground font-semibold">Service</th>
                <th className="text-left p-4 text-[10px] uppercase tracking-[0.15em] text-muted-foreground font-semibold">Anomaly Score</th>
                <th className="text-left p-4 text-[10px] uppercase tracking-[0.15em] text-muted-foreground font-semibold">Severity</th>
              </tr>
            </thead>
            <tbody>
              {anomalies.length === 0 ? (
                <tr>
                  <td colSpan={3} className="p-12 text-center">
                    <div className="flex flex-col items-center justify-center space-y-4">
                      <div className="p-4 bg-success/5 rounded-full border border-success/20">
                        <ShieldCheck className="w-8 h-8 text-success shadow-glow-success" />
                      </div>
                      <h2 className="text-lg font-black text-foreground uppercase tracking-widest italic">All Systems Nominal</h2>
                      <p className="text-xs text-muted-foreground max-w-xs mx-auto font-medium">
                        Real-time anomaly detection is active. No performance regressions or infrastructure drifts detected in the current cycle.
                      </p>
                    </div>
                  </td>
                </tr>
              ) : (
                anomalies.map((a: any, i: number) => {
                  const sevLower = (a.severity ?? "info").toLowerCase();
                  const rawScore = typeof a.anomaly_score === "number" ? a.anomaly_score : 0;
                  // Normalize display score to percentage [0, 100]
                  const displayPct = rawScore <= 0
                    ? (sevLower === "critical" ? 95 : sevLower === "high" ? 78 : sevLower === "medium" ? 55 : 12)
                    : Math.round(Math.min(rawScore <= 1 ? rawScore * 100 : rawScore, 100));

                  const isCritical = sevLower === "critical" || displayPct >= 85;
                  const isHigh = sevLower === "high" || displayPct >= 65;
                  const isMedium = sevLower === "medium" || sevLower === "warning" || displayPct >= 40;

                  const barColor = isCritical 
                    ? "bg-rose-500" 
                    : isHigh 
                      ? "bg-amber-500" 
                      : isMedium 
                        ? "bg-yellow-500" 
                        : "bg-emerald-500";

                  const badgeClass = isCritical
                    ? "bg-rose-500/15 text-rose-600 border-rose-500/30 font-bold"
                    : isHigh
                      ? "bg-amber-500/15 text-amber-600 border-amber-500/30 font-bold"
                      : isMedium
                        ? "bg-yellow-500/15 text-yellow-600 border-yellow-500/30 font-bold"
                        : "bg-emerald-500/15 text-emerald-600 border-emerald-500/30 font-bold";

                  const badgeLabel = isCritical ? "CRITICAL" : isHigh ? "HIGH" : isMedium ? "MEDIUM" : "LOW";

                  return (
                    <tr key={i} className="border-b border-border/30 last:border-0 hover:bg-muted/20 transition-colors">
                      <td className="p-4 font-mono font-bold text-foreground text-xs">{a.service ?? a.service_name ?? "unknown"}</td>
                      <td className="p-4">
                        <div className="flex items-center gap-3">
                          <span className="font-mono text-xs font-bold text-foreground w-10">
                            {displayPct}%
                          </span>
                          <div className="w-24 h-2 rounded-full bg-slate-200 dark:bg-slate-700 overflow-hidden">
                            <div
                              className={cn("h-full rounded-full transition-all duration-500", barColor)}
                              style={{ width: `${Math.max(displayPct, 6)}%` }}
                            />
                          </div>
                        </div>
                      </td>
                      <td className="p-4">
                        <span className={cn("px-2.5 py-1 rounded-md text-[10px] font-mono font-black border uppercase tracking-wider", badgeClass)}>
                          {badgeLabel}
                        </span>
                      </td>
                    </tr>
                  );
                })
              )}
            </tbody>
          </table>
        </GlassCard>
      )}
    </div>
  );
}
