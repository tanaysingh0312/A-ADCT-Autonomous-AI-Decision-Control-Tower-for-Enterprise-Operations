import { useEffect } from "react";
import { MetricChart } from "@/components/dashboard/MetricChart";
import { LoadingState } from "@/components/dashboard/LoadingState";
import { ErrorState } from "@/components/dashboard/ErrorState";
import { useTelemetry } from "@/hooks/use-api";
import { useDashboardStore } from "@/store/dashboard";

export default function TelemetryPage() {
  const telemetry = useTelemetry(2000);
  const { telemetryHistory, addTelemetry } = useDashboardStore();

  useEffect(() => {
    if (telemetry.data) {
      addTelemetry({
        cpu: telemetry.data.global_cpu_avg ?? 0,
        latency: telemetry.data.global_latency_p99 ?? 0,
        error_rate: telemetry.data.global_error_rate ?? 0,
        timestamp: new Date().toISOString(),
      });
    }
  }, [telemetry.data, addTelemetry]);

  const chartData = telemetryHistory.map((t) => ({
    time: new Date(t.timestamp).toLocaleTimeString().slice(0, 5),
    cpu: t.cpu,
    latency: t.latency,
    error_rate: t.error_rate,
  }));

  if (telemetry.isError && telemetryHistory.length === 0) {
    return (
      <div className="max-w-[1200px] mx-auto space-y-6">
        <h1 className="text-xl font-bold text-foreground">Telemetry</h1>
        <ErrorState message={telemetry.error?.message} />
      </div>
    );
  }

  return (
    <div className="max-w-[1200px] mx-auto space-y-5">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-xl font-bold text-foreground">Telemetry</h1>
          <p className="text-xs text-muted-foreground mt-0.5">Live system metrics · polling every 2s</p>
        </div>
        <div className="flex items-center gap-2 px-3 py-1.5 rounded-lg bg-success/10 border border-success/20">
          <div className="h-2 w-2 rounded-full bg-success status-pulse" />
          <span className="text-[10px] font-mono text-success uppercase tracking-wider">Live</span>
        </div>
      </div>

      {telemetryHistory.length === 0 ? (
        <LoadingState label="Waiting for telemetry data..." />
      ) : (
        <div className="grid grid-cols-1 gap-4 animate-fade-in">
          <MetricChart data={chartData} dataKey="cpu" title="CPU Usage" color="hsl(190, 95%, 45%)" unit="%" />
          <MetricChart data={chartData} dataKey="latency" title="Latency (ms)" color="hsl(42, 100%, 55%)" unit="ms" />
          <MetricChart data={chartData} dataKey="error_rate" title="Error Rate" color="hsl(0, 80%, 58%)" unit="%" />
        </div>
      )}
    </div>
  );
}
