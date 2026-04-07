import { cn } from "@/lib/utils";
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
                  const severity = a.severity ?? (a.anomaly_score > 0.8 ? "critical" : a.anomaly_score > 0.5 ? "warning" : "low");
                  return (
                    <tr key={i} className="border-b border-border/30 last:border-0 hover:bg-muted/20 transition-colors">
                      <td className="p-4 font-mono text-foreground text-xs">{a.service ?? a.service_name ?? "unknown"}</td>
                      <td className="p-4">
                        <div className="flex items-center gap-2">
                          <span className="font-mono text-xs text-foreground">{a.anomaly_score?.toFixed(3) ?? "—"}</span>
                          {typeof a.anomaly_score === "number" && (
                            <div className="w-16 h-1.5 rounded-full bg-muted overflow-hidden">
                              <div
                                className={cn(
                                  "h-full rounded-full",
                                  a.anomaly_score > 0.8 ? "bg-destructive" : a.anomaly_score > 0.5 ? "bg-warning" : "bg-success"
                                )}
                                style={{ width: `${Math.min(a.anomaly_score * 100, 100)}%` }}
                              />
                            </div>
                          )}
                        </div>
                      </td>
                      <td className="p-4">
                        <span className={cn(
                          "px-2 py-0.5 rounded text-[10px] font-mono font-medium",
                          severity === "critical" && "bg-destructive/15 text-destructive border border-destructive/20",
                          severity === "warning" && "bg-warning/15 text-warning border border-warning/20",
                          severity === "low" && "bg-success/15 text-success border border-success/20"
                        )}>
                          {severity.toUpperCase()}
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
