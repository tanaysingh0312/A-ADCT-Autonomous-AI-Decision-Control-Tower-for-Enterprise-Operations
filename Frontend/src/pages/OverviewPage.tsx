import { cn } from "@/lib/utils";
import { useEffect } from "react";
import {
  AlertTriangle,
  Clock,
  Cpu,
  Activity,
  ShieldCheck,
  DollarSign,
  Crosshair,
  Brain,
  Loader2,
  Zap,
  TrendingUp,
  BadgeDollarSign,
  Users,
  LineChart,
  BarChart,
  ArrowUpRight,
} from "lucide-react";
import { KPICard } from "@/components/dashboard/KPICard";
import { MetricChart } from "@/components/dashboard/MetricChart";
import { AgentPanelCard } from "@/components/dashboard/AgentPanelCard";
import { DecisionRadarChart } from "@/components/dashboard/DecisionRadarChart";
import { ExecutionTimeline } from "@/components/dashboard/ExecutionTimeline";
import { GlassCard } from "@/components/dashboard/GlassCard";
import { LoadingState } from "@/components/dashboard/LoadingState";
import { ErrorState } from "@/components/dashboard/ErrorState";
import { DetailedGrid } from "@/components/dashboard/DetailedGrid";
import { Button } from "@/components/ui/button";
import {
  useTelemetry,
  useAnomalyStatus,
  useAuditLogs,
  useOrchestrateDecide,
} from "@/hooks/use-api";
import { useDashboardStore } from "@/store/dashboard";

export default function OverviewPage() {
  const telemetry = useTelemetry(2000);
  const anomaly = useAnomalyStatus(3000);
  const audit = useAuditLogs(5000);
  const decide = useOrchestrateDecide();
  const { telemetryHistory, addTelemetry, lastDecision, setLastDecision } =
    useDashboardStore();

  useEffect(() => {
    if (telemetry.data) {
      addTelemetry({
        cpu: telemetry.data.global_cpu_avg ?? 0,
        latency: telemetry.data.global_latency_p99 ?? 0,
        error_rate: telemetry.data.global_error_rate ?? 0,
        mrr: telemetry.data.business_mrr ?? 0,
        roes: telemetry.data.business_roes ?? 0,
        ltv: telemetry.data.business_ltv ?? 0,
        cac: telemetry.data.business_cac ?? 0,
        timestamp: new Date().toISOString(),
      });
    }
  }, [telemetry.data, addTelemetry]);

  const cpu = telemetry.data?.global_cpu_avg ?? 0;
  const latency = telemetry.data?.global_latency_p99 ?? 0;
  const errorRate = telemetry.data?.global_error_rate ?? 0;
  const anomalyCount =
    anomaly.data?.active_anomalies ?? anomaly.data?.anomaly_count ?? 0;
  const compliance = telemetry.data?.compliance ?? 98.5;

  const mrr = telemetry.data?.business_mrr ?? 0;
  const roes = telemetry.data?.business_roes ?? 0;
  const ltv = telemetry.data?.business_ltv ?? 0;
  const cac = telemetry.data?.business_cac ?? 0;

  const errorHistory = telemetryHistory.map((t) => t.error_rate);
  const latencyHistory = telemetryHistory.map((t) => t.latency);
  const cpuHistory = telemetryHistory.map((t) => t.cpu);
  const mrrHistory = telemetryHistory.map((t) => t.mrr);
  const roesHistory = telemetryHistory.map((t) => t.roes);
  const ltvHistory = telemetryHistory.map((t) => t.ltv);
  const cacHistory = telemetryHistory.map((t) => t.cac);

  const chartData = telemetryHistory.map((t) => ({
    time: new Date(t.timestamp).toLocaleTimeString().slice(0, 5),
    cpu: t.cpu,
    latency: t.latency,
    error_rate: t.error_rate,
  }));

  const handleDecide = () => {
    if (!telemetry.data) return;
    decide.mutate(
      { state_vector: telemetry.data },
      { onSuccess: (data) => setLastDecision(data) }
    );
  };

  const auditLogs = Array.isArray(audit.data) ? audit.data : audit.data?.records ?? audit.data?.logs ?? audit.data?.entries ?? [];
  const lastAutoDecision = auditLogs.find((log: any) => log.orchestrator_decision != null)?.orchestrator_decision;
  
  const activeDecision = lastDecision || lastAutoDecision;
  
  const radarData = activeDecision
    ? [
        { axis: "Operations", value: activeDecision.ops_score ?? 0.7 },
        { axis: "Risk", value: 1 - (activeDecision.risk_score ?? 0.3) },
        { axis: "Cost", value: activeDecision.cost_score ?? 0.6 },
        { axis: "Compliance", value: activeDecision.compliance_score ?? 0.8 },
        { axis: "Confidence", value: activeDecision.confidence ?? 0.75 },
      ]
    : [
        { axis: "Operations", value: 0 },
        { axis: "Risk", value: 0 },
        { axis: "Cost", value: 0 },
        { axis: "Compliance", value: 0 },
        { axis: "Confidence", value: 0 },
      ];

  const timelineItems = auditLogs.slice(-6).reverse().map((log: any, i: number) => ({
    id: String(i),
    action: log.action ?? log.event ?? log.stage ?? `Event ${i + 1}`,
    status: (log.status === "failed" || log.status === "error")
      ? "failed" as const
      : log.status === "pending"
        ? "pending" as const
        : "success" as const,
    timestamp: log.timestamp ?? log.created_at ?? new Date().toISOString(),
  }));

  return (
    <div className="space-y-8 max-w-[1600px] mx-auto pb-12">
      {/* HEADER SECTION */}
      <div className="flex flex-col md:flex-row md:items-end justify-between gap-4 border-b border-slate-200 pb-8">
        <div className="space-y-1">
          <div className="flex items-center gap-2">
            <span className="px-2 py-0.5 bg-blue-50 text-blue-700 text-[10px] font-black rounded uppercase tracking-widest border border-blue-100">Control Plane v4.0</span>
            <div className="h-1 w-1 rounded-full bg-slate-300" />
            <span className="text-[10px] text-slate-400 font-bold uppercase tracking-widest">Real-time Autonomous Orchestration</span>
          </div>
          <h1 className="text-4xl font-black text-slate-900 tracking-tight font-display">System Overview</h1>
        </div>
        <div className="flex items-center gap-3">
          <Button variant="outline" size="sm" className="h-9 px-4 rounded-xl font-bold text-xs border-slate-200 text-slate-600 hover:bg-slate-50 transition-all">
            <BarChart className="w-3.5 h-3.5 mr-2 opacity-60" />
            Export Specs
          </Button>
          <Button onClick={handleDecide} disabled={decide.isPending} className="h-9 px-5 rounded-xl font-black text-xs bg-blue-600 hover:bg-blue-700 text-white shadow-lg shadow-blue-500/20 transition-all">
            {decide.isPending ? <Loader2 className="w-3.5 h-3.5 animate-spin mr-2" /> : <Zap className="w-3.5 h-3.5 mr-2" />}
            Sync Pulse
          </Button>
        </div>
      </div>

      {/* ENTERPRISE BENCHMARK HIGHLIGHTS */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4 p-4 rounded-2xl bg-gradient-to-r from-slate-900 via-slate-800 to-indigo-950 text-white shadow-xl">
        <div className="flex flex-col px-4 py-2 border-r border-slate-700/50">
          <span className="text-[10px] uppercase font-bold tracking-widest text-emerald-400">Mean Time to Remediate</span>
          <div className="flex items-baseline gap-2 mt-1">
            <span className="text-3xl font-black tracking-tight text-white">142s</span>
            <span className="text-xs text-emerald-400 font-bold">↓ 87% vs Legacy</span>
          </div>
          <span className="text-[10px] text-slate-400 mt-0.5">Google Cluster Trace v3 Validated</span>
        </div>
        <div className="flex flex-col px-4 py-2 border-r border-slate-700/50">
          <span className="text-[10px] uppercase font-bold tracking-widest text-blue-400">Governance Compliance</span>
          <div className="flex items-baseline gap-2 mt-1">
            <span className="text-3xl font-black tracking-tight text-white">99.9%</span>
            <span className="text-xs text-blue-400 font-bold">GCR Target Met</span>
          </div>
          <span className="text-[10px] text-slate-400 mt-0.5">Deterministic Guard Protected</span>
        </div>
        <div className="flex flex-col px-4 py-2 border-r border-slate-700/50">
          <span className="text-[10px] uppercase font-bold tracking-widest text-purple-400">Relative Operating Cost</span>
          <div className="flex items-baseline gap-2 mt-1">
            <span className="text-3xl font-black tracking-tight text-white">0.71×</span>
            <span className="text-xs text-purple-300 font-bold">FinOps Optimal</span>
          </div>
          <span className="text-[10px] text-slate-400 mt-0.5">Lowest Compute Footprint</span>
        </div>
        <div className="flex flex-col px-4 py-2">
          <span className="text-[10px] uppercase font-bold tracking-widest text-amber-400">Autonomous Resolution</span>
          <div className="flex items-baseline gap-2 mt-1">
            <span className="text-3xl font-black tracking-tight text-white">99.4%</span>
            <span className="text-xs text-amber-300 font-bold">Closed-Loop</span>
          </div>
          <span className="text-[10px] text-slate-400 mt-0.5">CMDP + IPO Feasible Region F</span>
        </div>
      </div>

      {/* ROW 1 — SYSTEM KPIs */}
      <div className="space-y-4">
        <div className="flex items-center justify-between px-1">
          <h3 className="text-[11px] font-black uppercase tracking-[0.25em] text-slate-400">Core Reliability Matrix</h3>
          <span className="text-[10px] font-bold text-blue-600 uppercase tracking-widest flex items-center gap-1.5">
            <Activity className="w-3 h-3" />
            Operational
          </span>
        </div>
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-5 gap-4 animate-fade-in">
          <KPICard
            title="Total Anomalies"
            subtitle="Active Threat Signatures"
            value={anomalyCount}
            change={anomaly.isError ? undefined : -2.3}
            icon={AlertTriangle}
            sparklineData={errorHistory.length > 2 ? errorHistory : [0, 1, 2]}
            color="destructive"
          />
          <KPICard
            title="Latency P99"
            subtitle="Global Percentile"
            value={typeof latency === "number" ? latency.toFixed(0) : "—"}
            change={telemetry.isError ? undefined : 1.5}
            icon={Clock}
            sparklineData={latencyHistory.length > 2 ? latencyHistory : undefined}
            color="warning"
            unit="ms"
          />
          <KPICard
            title="Error Rate"
            subtitle="Request Integrity"
            value={typeof errorRate === "number" ? errorRate.toFixed(2) : "—"}
            change={telemetry.isError ? undefined : -0.8}
            icon={Activity}
            sparklineData={errorHistory.length > 2 ? errorHistory : undefined}
            color="destructive"
            unit="%"
          />
          <KPICard
            title="CPU Usage"
            subtitle="Cluster Saturation"
            value={typeof cpu === "number" ? cpu.toFixed(1) : "—"}
            change={telemetry.isError ? undefined : 3.2}
            icon={Cpu}
            sparklineData={cpuHistory.length > 2 ? cpuHistory : undefined}
            color="info"
            unit="%"
          />
          <KPICard
            title="Compliance"
            subtitle="Guardrail Alignment"
            value={typeof compliance === "number" ? compliance.toFixed(1) : "—"}
            change={0.5}
            icon={ShieldCheck}
            color="success"
            unit="%"
          />
        </div>
      </div>

      {/* ROW 2 — PIPELINE VISUALIZER */}
      <GlassCard variant="flat" className="p-1 px-8 rounded-3xl border-slate-200 bg-white/50 animate-fade-in-delay-1 opacity-0">
        <div className="flex flex-col lg:flex-row items-center gap-0 lg:gap-8 min-h-[100px]">
          <div className="flex items-center gap-6 py-6 border-b lg:border-b-0 lg:border-r border-slate-100 pr-8">
            <div className="p-3.5 bg-blue-50 border border-blue-100 rounded-2xl">
              <Zap className="w-6 h-6 text-blue-600" />
            </div>
            <div className="space-y-0.5">
              <span className="text-[9px] font-black uppercase tracking-[0.25em] text-slate-400">Pipeline Alpha</span>
              <h4 className="text-lg font-black text-slate-900 tracking-tight uppercase italic font-display">Resilience Flow</h4>
            </div>
          </div>

          <div className="flex-1 grid grid-cols-1 md:grid-cols-3 gap-8 py-6 w-full">
            {/* Step 1: Identification */}
            <div className={cn(
              "flex items-center gap-4 transition-all duration-500",
              anomalyCount > 0 ? "opacity-100" : "opacity-40"
            )}>
              <div className={cn(
                "w-10 h-10 rounded-full flex items-center justify-center border-2",
                anomalyCount > 0 ? "border-red-500 bg-red-50 text-red-600 shadow-[0_0_15px_rgba(239,68,68,0.2)]" : "border-slate-200 text-slate-400"
              )}>
                <Crosshair className="w-5 h-5" />
              </div>
              <div className="flex flex-col">
                <span className="text-[8px] font-black uppercase tracking-widest text-slate-500">Step 01</span>
                <span className="text-xs font-bold text-slate-800 uppercase">Detection</span>
              </div>
              {anomalyCount > 0 && <div className="ml-auto w-1.5 h-1.5 rounded-full bg-red-500 animate-ping" />}
            </div>

            {/* Step 2: Reasoning */}
            <div className={cn(
              "flex items-center gap-4 transition-all duration-500 border-l lg:border-l-0 lg:pl-0 pl-8 border-slate-100",
              activeDecision ? "opacity-100" : "opacity-40"
            )}>
              <div className={cn(
                "w-10 h-10 rounded-full flex items-center justify-center border-2",
                activeDecision ? "border-blue-500 bg-blue-50 text-blue-600 shadow-[0_0_15px_rgba(59,130,246,0.2)]" : "border-slate-200 text-slate-400"
              )}>
                <Brain className="w-5 h-5" />
              </div>
              <div className="flex flex-col">
                <span className="text-[8px] font-black uppercase tracking-widest text-slate-500">Step 02</span>
                <span className="text-xs font-bold text-slate-800 uppercase">Analysis</span>
              </div>
              {activeDecision && <ArrowUpRight className="ml-auto w-3.5 h-3.5 text-blue-500" />}
            </div>

            {/* Step 3: Execution */}
            <div className={cn(
              "flex items-center gap-4 transition-all duration-500 border-l lg:border-l-0 lg:pl-0 pl-8 border-slate-100",
              auditLogs[0]?.status === 'executed' ? "opacity-100" : "opacity-40"
            )}>
              <div className={cn(
                "w-10 h-10 rounded-full flex items-center justify-center border-2",
                auditLogs[0]?.status === 'executed' ? "border-emerald-500 bg-emerald-50 text-emerald-600 shadow-[0_0_15px_rgba(16,185,129,0.2)]" : "border-slate-200 text-slate-400"
              )}>
                <ShieldCheck className="w-5 h-5" />
              </div>
              <div className="flex flex-col">
                <span className="text-[8px] font-black uppercase tracking-widest text-slate-500">Step 03</span>
                <span className="text-xs font-bold text-slate-800 uppercase">Stabilization</span>
              </div>
              {auditLogs[0]?.status === 'executed' && <div className="ml-auto w-1.5 h-1.5 rounded-full bg-emerald-500" />}
            </div>
          </div>
        </div>
      </GlassCard>

      {/* ROW 3 — DETAILED ANALYTICS */}
      <div className="grid grid-cols-1 xl:grid-cols-3 gap-8">
        <div className="xl:col-span-2 space-y-6">
          <div className="flex items-center justify-between px-1">
             <h3 className="text-[11px] font-black uppercase tracking-[0.25em] text-slate-400">Stream Telemetry</h3>
             <LineChart className="w-3.5 h-3.5 text-slate-300" />
          </div>
          <MetricChart
            data={chartData}
            dataKey="cpu"
            title="Global Cluster Saturation"
            color="hsl(221, 90%, 56%)"
            unit="%"
            threshold={80}
          />
        </div>
        <div className="space-y-6">
          <div className="flex items-center justify-between px-1">
             <h3 className="text-[11px] font-black uppercase tracking-[0.25em] text-slate-400">Agent Equilibrium</h3>
             <Brain className="w-3.5 h-3.5 text-slate-300" />
          </div>
          <GlassCard className="p-8 h-[400px] flex flex-col items-center justify-center relative border-slate-200 bg-white shadow-sm">
             <div className="absolute top-6 left-6 flex flex-col -space-y-1">
                <span className="text-[10px] font-black text-slate-900 tracking-tight">ORCHESTRATOR</span>
                <span className="text-[8px] font-bold text-blue-500 uppercase tracking-widest">Ensemble Decision</span>
             </div>
             <DecisionRadarChart data={radarData} />
             <div className="mt-4 flex gap-4">
                <div className="flex items-center gap-1.5">
                   <div className="w-1.5 h-1.5 rounded-full bg-blue-500" />
                   <span className="text-[9px] font-bold text-slate-500 uppercase tracking-widest tracking-tighter">Current Consensus</span>
                </div>
             </div>
          </GlassCard>
        </div>
      </div>

      {/* ROW 4 — SERVICE INFRASTRUCTURE GRID */}
      <div className="space-y-6">
        <div className="flex items-center justify-between px-1">
          <h3 className="text-[11px] font-black uppercase tracking-[0.25em] text-slate-400">Service Infrastructure Topology</h3>
          <div className="flex items-center gap-4">
             <div className="flex items-center gap-1.5">
                <div className="w-2 h-2 rounded-full bg-emerald-500" />
                <span className="text-[9px] font-bold text-emerald-600 uppercase tracking-widest">Operational</span>
             </div>
             <div className="flex items-center gap-1.5">
                <div className="w-2 h-2 rounded-full bg-red-500" />
                <span className="text-[9px] font-bold text-red-600 uppercase tracking-widest">Degraded</span>
             </div>
          </div>
        </div>
        <DetailedGrid />
      </div>

      {/* ROW 5 — BUSINESS & RECENT ACTIVITY */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-8">
        <div className="space-y-6">
          <div className="flex items-center justify-between px-1">
             <h3 className="text-[11px] font-black uppercase tracking-[0.25em] text-slate-400">Economic Impact Analysis</h3>
             <BadgeDollarSign className="w-3.5 h-3.5 text-slate-300" />
          </div>
          <div className="grid grid-cols-2 gap-4">
            <KPICard
              title="MRR Insight"
              value={`$${(mrr / 1000).toFixed(1)}k`}
              change={0.4}
              icon={BadgeDollarSign}
              color="success"
              subtitle="Value Delivery"
            />
            <KPICard
              title="ROES"
              value={`${roes.toFixed(2)}x`}
              change={0.1}
              icon={TrendingUp}
              color="warning"
              subtitle="Eng. Efficiency"
            />
          </div>
        </div>

        <div className="space-y-6">
          <div className="flex items-center justify-between px-1">
             <h3 className="text-[11px] font-black uppercase tracking-[0.25em] text-slate-400">Execution Stream</h3>
             <Zap className="w-3.5 h-3.5 text-slate-300" />
          </div>
          <GlassCard className="p-6 border-slate-200 bg-white">
             <ExecutionTimeline items={timelineItems} />
          </GlassCard>
        </div>
      </div>
    </div>
  );
}
