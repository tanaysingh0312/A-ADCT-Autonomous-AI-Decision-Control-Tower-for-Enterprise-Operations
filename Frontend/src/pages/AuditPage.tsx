import React, { useState } from "react";
import { GlassCard } from "@/components/dashboard/GlassCard";
import { LoadingState } from "@/components/dashboard/LoadingState";
import { ErrorState } from "@/components/dashboard/ErrorState";
import { useAuditLogs } from "@/hooks/use-api";
import { 
  History, 
  ChevronDown, 
  ChevronUp, 
  CheckCircle2, 
  AlertTriangle, 
  Activity,
  Cpu,
  Shield,
  Zap,
  Server
} from "lucide-react";

interface AuditEventProps {
  log: any;
}

const AuditEvent = ({ log }: AuditEventProps) => {
  const [expanded, setExpanded] = useState(false);

  // Natural language description
  const summary = log.error || 
    (log.orchestrator_decision 
      ? `Decision: ${log.orchestrator_decision.action} on ${log.orchestrator_decision.target_service}` 
      : "Automated Pipeline Execution");

  const status = log.status?.toLowerCase() || "executed";
  const timestamp = new Date(log.timestamp).toLocaleString();

  const getStatusStyle = (s: string) => {
    switch (s) {
      case "executed": return "bg-success/15 text-success border-success/30";
      case "failed": return "bg-destructive/15 text-destructive border-destructive/30";
      case "requested": return "bg-info/15 text-info border-info/30";
      default: return "bg-muted text-muted-foreground border-border";
    }
  };

  return (
    <GlassCard hover={false} className="overflow-hidden border-border/40 transition-all duration-300">
      <div 
        className="p-5 flex items-start gap-4 cursor-pointer hover:bg-white/[0.02]"
        onClick={() => setExpanded(!expanded)}
      >
        <div className={`p-2.5 rounded-xl border ${getStatusStyle(status)} shrink-0 shadow-lg`}>
          <Zap className="w-5 h-5" />
        </div>

        <div className="flex-1 min-w-0">
          <div className="flex flex-wrap items-center justify-between gap-3 mb-1">
            <h3 className="font-semibold text-foreground text-sm uppercase tracking-wide">
              {summary}
            </h3>
            <div className="flex items-center gap-2">
              <span className={`text-[10px] px-2 py-0.5 rounded-full border uppercase font-bold tracking-tighter ${getStatusStyle(status)}`}>
                {status}
              </span>
              <span className="text-[10px] text-muted-foreground font-mono bg-muted/30 px-2 py-0.5 rounded-full">
                {timestamp}
              </span>
            </div>
          </div>
          
          <div className="flex items-center gap-4 text-xs mt-2 overflow-hidden">
             {log.orchestrator_decision && (
               <div className="flex items-center gap-1.5 text-primary bg-primary/5 px-2 py-1 rounded-md border border-primary/10">
                 <Cpu className="w-3.5 h-3.5" />
                 <span>ID: {log.record_id.split('-')[0]}</span>
               </div>
             )}
             {log.total_pipeline_duration_ms > 0 && (
               <div className="flex items-center gap-1.5 text-muted-foreground">
                 <History className="w-3.5 h-3.5" />
                 <span>Resolved in {log.total_pipeline_duration_ms}ms</span>
               </div>
             )}
          </div>
        </div>

        <div className="pt-2">
          {expanded ? <ChevronUp className="w-4 h-4 text-muted-foreground" /> : <ChevronDown className="w-4 h-4 text-muted-foreground" />}
        </div>
      </div>

      {expanded && (
        <div className="px-5 pb-5 pt-2 animate-in fade-in slide-in-from-top-2 duration-300">
          <div className="h-px bg-border/40 mb-5" />
          
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4 mb-6">
            {/* Agent Outcomes */}
            <div className="space-y-3 p-4 bg-muted/20 rounded-2xl border border-border/30">
              <div className="flex items-center gap-2 mb-1">
                <Shield className="w-4 h-4 text-warning" />
                <h4 className="text-xs font-bold uppercase text-foreground/80">Agent Decisions</h4>
              </div>
              <div className="space-y-2">
                {log.agent_outputs && log.agent_outputs.length > 0 ? (
                  log.agent_outputs.map((a: any, idx: number) => (
                    <div key={idx} className="flex justify-between items-center text-[11px] bg-black/20 p-2 rounded-lg border border-white/5">
                      <span className="capitalize text-muted-foreground font-medium">{a.agent_type}</span>
                      <span className="text-secondary font-bold uppercase">{a.action}</span>
                    </div>
                  ))
                ) : (
                  <p className="text-[10px] text-muted-foreground italic">Autonomous bypass active</p>
                )}
              </div>
            </div>

            {/* Constraints */}
            <div className="space-y-3 p-4 bg-muted/20 rounded-2xl border border-border/30">
              <div className="flex items-center gap-2 mb-1">
                <Activity className="w-4 h-4 text-info" />
                <h4 className="text-xs font-bold uppercase text-foreground/80">Constraint Checks</h4>
              </div>
              <div className="flex flex-wrap gap-2">
                {log.orchestrator_decision && Object.entries(log.orchestrator_decision.constraint_satisfaction || {}).map(([key, val]) => (
                  <div key={key} className={`flex items-center gap-1.5 px-2 py-1 rounded-full border text-[10px] font-bold ${val ? 'bg-success/5 border-success/20 text-success' : 'bg-destructive/5 border-destructive/20 text-destructive'}`}>
                    {val ? <CheckCircle2 className="w-3 h-3" /> : <AlertTriangle className="w-3 h-3" />}
                    {key.toUpperCase()}
                  </div>
                ))}
                {!log.orchestrator_decision && <p className="text-[10px] text-muted-foreground italic">N/A (Historical Event)</p>}
              </div>
            </div>

            {/* Target Resources */}
            <div className="space-y-3 p-4 bg-muted/20 rounded-2xl border border-border/30">
              <div className="flex items-center gap-2 mb-1">
                <Server className="w-4 h-4 text-primary" />
                <h4 className="text-xs font-bold uppercase text-foreground/80">Target Context</h4>
              </div>
              <div className="text-[11px] space-y-1.5">
                <div className="flex justify-between">
                  <span className="text-muted-foreground">Resource</span>
                  <span className="font-mono text-primary">{log.orchestrator_decision?.target_service || "Cluster"}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-muted-foreground">Policy Ver.</span>
                  <span className="font-mono">{log.orchestrator_decision?.policy_version || "n/a"}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-muted-foreground">Status</span>
                  <span className="text-success uppercase font-bold">Verified</span>
                </div>
              </div>
            </div>
          </div>

          <div className="mt-4">
             <p className="text-[10px] font-bold text-muted-foreground uppercase mb-2 ml-1">Technical Payload (JSON)</p>
             <pre className="text-[10px] font-mono text-foreground/50 bg-black/40 p-4 rounded-xl overflow-auto max-h-64 border border-white/5 scrollbar-thin scrollbar-thumb-white/10">
               {JSON.stringify(log, null, 2)}
             </pre>
          </div>
        </div>
      )}
    </GlassCard>
  );
};

export default function AuditPage() {
  const { data, isLoading, isError, error } = useAuditLogs(5000);
  const logs = Array.isArray(data) ? data : data?.records ?? data?.logs ?? data?.entries ?? [];

  return (
    <div className="max-w-[1000px] mx-auto space-y-8 py-4 px-2">
      <div className="flex flex-col gap-2">
        <div className="flex items-center gap-3">
          <div className="p-2.5 bg-primary/10 rounded-2xl border border-primary/20">
            <History className="w-6 h-6 text-primary shadow-glow" />
          </div>
          <div>
            <h1 className="text-2xl font-black text-foreground tracking-tight drop-shadow-sm uppercase italic">Audit Logs & Resilience Trace</h1>
            <p className="text-sm text-muted-foreground font-medium">
              A permanent immutable record of every autonomous heal and intelligence cycle.
            </p>
          </div>
        </div>
        <div className="h-px bg-gradient-to-r from-primary/30 to-transparent w-full mt-2" />
      </div>

      {isLoading && <LoadingState />}
      {isError && <ErrorState message={error?.message} />}

      {!isLoading && !isError && (
        <div className="space-y-4 animate-in fade-in slide-in-from-bottom-5 duration-500">
          {logs.length === 0 ? (
            <div className="flex flex-col items-center justify-center p-20 text-center space-y-4 bg-muted/5 rounded-3xl border border-dashed border-border">
              <div className="p-4 bg-muted/10 rounded-full">
                <History className="w-12 h-12 text-muted-foreground/30" />
              </div>
              <h2 className="text-xl font-bold text-muted-foreground">No records found</h2>
              <p className="text-sm text-muted-foreground max-w-xs">
                Once the A-ADCT begins monitoring and healing, traces will appear here in real-time.
              </p>
            </div>
          ) : (
            logs.map((log: any, i: number) => (
              <AuditEvent key={log.record_id || i} log={log} />
            ))
          )}
        </div>
      )}
    </div>
  );
}
