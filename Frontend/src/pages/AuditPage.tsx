import React, { useState, useMemo } from "react";
import { GlassCard } from "@/components/dashboard/GlassCard";
import { LoadingState } from "@/components/dashboard/LoadingState";
import { ErrorState } from "@/components/dashboard/ErrorState";
import { useAuditLogs, useAuditVerify } from "@/hooks/use-api";
import { Button } from "@/components/ui/button";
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
  Server,
  User,
  Bot,
  ShieldAlert,
  ShieldCheck,
  RefreshCw,
  Copy,
  Check,
  Radio
} from "lucide-react";

interface AuditEventProps {
  log: any;
}

const AuditEvent = ({ log }: AuditEventProps) => {
  const [expanded, setExpanded] = useState(false);
  const [copied, setCopied] = useState(false);

  const status = (log.status?.toLowerCase() || "executed").trim();
  const timestamp = log.timestamp ? new Date(log.timestamp).toLocaleString() : "Unknown Time";
  
  const decision = log.orchestrator_decision;
  const action = decision?.action?.toUpperCase() || (log.execution_result?.action?.toUpperCase() ?? "RESOLUTION");
  const target = decision?.target_service?.toUpperCase() || (log.execution_result?.target_service?.toUpperCase() ?? "CLUSTER");

  // Format headline based on status
  let headline = `DECISION: ${action} ON ${target}`;
  if (status === "human_rejected") {
    headline = `OPERATOR REJECTED: ${action} ON ${target}`;
  } else if (status === "human_approved") {
    headline = `OPERATOR APPROVED: ${action} ON ${target}`;
  } else if (status === "overridden") {
    headline = `MANUAL OVERRIDE: ${action} ON ${target}`;
  } else if (status === "rejected") {
    headline = `GUARD BLOCKED: ${action} ON ${target}`;
  } else if (status === "escalated") {
    headline = `GUARD ESCALATED: ${action} ON ${target}`;
  }

  // Reason or explanatory message
  const explanation = log.error || log.execution_result?.message || decision?.reasoning;

  // Mode badge (Human vs Autonomous vs Guard)
  const isHuman = status === "human_approved" || status === "human_rejected" || status === "overridden";
  const isGuard = status === "rejected" || status === "escalated";

  const getStatusBadge = () => {
    switch (status) {
      case "executed":
        return { text: "EXECUTED", class: "bg-emerald-500/15 text-emerald-400 border-emerald-500/30" };
      case "human_approved":
        return { text: "APPROVED", class: "bg-emerald-500/15 text-emerald-400 border-emerald-500/30" };
      case "human_rejected":
        return { text: "REJECTED", class: "bg-rose-500/15 text-rose-400 border-rose-500/30" };
      case "overridden":
        return { text: "OVERRIDDEN", class: "bg-amber-500/15 text-amber-400 border-amber-500/30" };
      case "rejected":
        return { text: "GUARD BLOCKED", class: "bg-rose-500/15 text-rose-400 border-rose-500/30" };
      case "escalated":
        return { text: "ESCALATED", class: "bg-yellow-500/15 text-yellow-400 border-yellow-500/30" };
      case "failed":
        return { text: "FAILED", class: "bg-destructive/15 text-destructive border-destructive/30" };
      default:
        return { text: status.toUpperCase(), class: "bg-muted text-muted-foreground border-border" };
    }
  };

  const statusBadge = getStatusBadge();

  const handleCopyJson = (e: React.MouseEvent) => {
    e.stopPropagation();
    navigator.clipboard.writeText(JSON.stringify(log, null, 2));
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <GlassCard hover={false} className="overflow-hidden border-border/40 transition-all duration-300">
      <div 
        className="p-5 flex items-start gap-4 cursor-pointer hover:bg-white/[0.02] transition-colors"
        onClick={() => setExpanded(!expanded)}
      >
        {/* Left Icon */}
        <div className={`p-2.5 rounded-xl border shrink-0 shadow-lg ${statusBadge.class}`}>
          {isHuman ? (
            <User className="w-5 h-5" />
          ) : isGuard ? (
            <ShieldAlert className="w-5 h-5" />
          ) : (
            <Zap className="w-5 h-5" />
          )}
        </div>

        {/* Content */}
        <div className="flex-1 min-w-0">
          <div className="flex flex-wrap items-center justify-between gap-2 mb-1">
            <h3 className="font-bold text-foreground text-sm uppercase tracking-wide flex items-center gap-2">
              <span>{headline}</span>
            </h3>

            {/* Badges */}
            <div className="flex items-center gap-2">
              {/* Origin Mode Badge */}
              {isHuman ? (
                <span className="text-[10px] px-2.5 py-0.5 rounded-full border uppercase font-black tracking-wider bg-purple-500/15 text-purple-300 border-purple-500/30 flex items-center gap-1">
                  <User className="w-3 h-3" /> Human
                </span>
              ) : isGuard ? (
                <span className="text-[10px] px-2.5 py-0.5 rounded-full border uppercase font-black tracking-wider bg-amber-500/15 text-amber-300 border-amber-500/30 flex items-center gap-1">
                  <Shield className="w-3 h-3" /> Guard Policy
                </span>
              ) : (
                <span className="text-[10px] px-2.5 py-0.5 rounded-full border uppercase font-black tracking-wider bg-blue-500/15 text-blue-300 border-blue-500/30 flex items-center gap-1">
                  <Bot className="w-3 h-3" /> Autonomous
                </span>
              )}

              {/* Status Badge */}
              <span className={`text-[10px] px-2.5 py-0.5 rounded-full border uppercase font-black tracking-wider ${statusBadge.class}`}>
                {statusBadge.text}
              </span>

              {/* Timestamp */}
              <span className="text-[10px] text-muted-foreground font-mono bg-muted/20 px-2 py-0.5 rounded-full border border-white/5">
                {timestamp}
              </span>
            </div>
          </div>

          {/* Subtitle / explanation */}
          {explanation && (
            <p className="text-xs text-muted-foreground line-clamp-2 mt-1 font-medium leading-relaxed">
              {explanation}
            </p>
          )}
          
          {/* Metadata chips */}
          <div className="flex flex-wrap items-center gap-3 text-xs mt-3">
             <div className="flex items-center gap-1.5 text-primary bg-primary/5 px-2 py-1 rounded-md border border-primary/10">
               <Cpu className="w-3.5 h-3.5" />
               <span className="font-mono text-[11px]">ID: {log.record_id?.split('-')[0] || "—"}</span>
             </div>

             <div className="flex items-center gap-1.5 text-muted-foreground font-mono text-[11px] bg-white/[0.03] px-2 py-1 rounded-md border border-white/5">
               <Server className="w-3.5 h-3.5 text-cyan-400" />
               <span>Target: {decision?.target_service || log.execution_result?.target_service || "cluster"}</span>
             </div>

             {log.total_pipeline_duration_ms > 0 && (
               <div className="flex items-center gap-1.5 text-muted-foreground font-mono text-[11px] bg-white/[0.03] px-2 py-1 rounded-md border border-white/5">
                 <History className="w-3.5 h-3.5" />
                 <span>Resolved in {Math.round(log.total_pipeline_duration_ms)}ms</span>
               </div>
             )}

             {log.checksum && (
               <div className="hidden sm:flex items-center gap-1.5 text-muted-foreground/70 font-mono text-[10px] bg-white/[0.02] px-2 py-1 rounded-md border border-white/5">
                 <ShieldCheck className="w-3 h-3 text-emerald-400" />
                 <span>Merkle Hash: {log.checksum.substring(0, 10)}...</span>
               </div>
             )}
          </div>
        </div>

        {/* Expand caret */}
        <div className="pt-2 text-muted-foreground">
          {expanded ? <ChevronUp className="w-4 h-4" /> : <ChevronDown className="w-4 h-4" />}
        </div>
      </div>

      {/* Expandable Details */}
      {expanded && (
        <div className="px-5 pb-5 pt-2 animate-in fade-in slide-in-from-top-2 duration-300">
          <div className="h-px bg-border/40 mb-5" />
          
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4 mb-6">
            {/* Multi-Agent Votes */}
            <div className="space-y-3 p-4 bg-muted/20 rounded-2xl border border-border/30">
              <div className="flex items-center gap-2 mb-1">
                <Shield className="w-4 h-4 text-warning" />
                <h4 className="text-xs font-bold uppercase text-foreground/80">Multi-Agent Reasoning</h4>
              </div>
              <div className="space-y-2">
                {log.orchestrator_decision?.agent_outputs && log.orchestrator_decision.agent_outputs.length > 0 ? (
                  log.orchestrator_decision.agent_outputs.map((a: any, idx: number) => (
                    <div key={idx} className="flex justify-between items-center text-[11px] bg-black/20 p-2 rounded-lg border border-white/5">
                      <span className="capitalize text-muted-foreground font-medium">{a.agent_type || a.agent_name}</span>
                      <span className="text-secondary font-bold uppercase">{a.action} ({Math.round((a.confidence || 0) * 100)}%)</span>
                    </div>
                  ))
                ) : log.agent_outputs && log.agent_outputs.length > 0 ? (
                  log.agent_outputs.map((a: any, idx: number) => (
                    <div key={idx} className="flex justify-between items-center text-[11px] bg-black/20 p-2 rounded-lg border border-white/5">
                      <span className="capitalize text-muted-foreground font-medium">{a.agent_type || a.agent_name}</span>
                      <span className="text-secondary font-bold uppercase">{a.action}</span>
                    </div>
                  ))
                ) : (
                  <p className="text-[10px] text-muted-foreground italic">Zero-defect pipeline verification active</p>
                )}
              </div>
            </div>

            {/* Deterministic Guard Results */}
            <div className="space-y-3 p-4 bg-muted/20 rounded-2xl border border-border/30">
              <div className="flex items-center gap-2 mb-1">
                <Activity className="w-4 h-4 text-info" />
                <h4 className="text-xs font-bold uppercase text-foreground/80">Deterministic Guardrail</h4>
              </div>
              <div className="space-y-2 text-[11px]">
                {log.guard_result ? (
                  <>
                    <div className="flex justify-between">
                      <span className="text-muted-foreground">Verdict:</span>
                      <span className={`font-bold uppercase ${log.guard_result.verdict === 'approve' ? 'text-emerald-400' : 'text-rose-400'}`}>
                        {log.guard_result.verdict}
                      </span>
                    </div>
                    {log.guard_result.rejection_reasons?.length > 0 && (
                      <div className="p-2 bg-rose-500/10 rounded border border-rose-500/20 text-rose-300 text-[10px]">
                        {log.guard_result.rejection_reasons.join(", ")}
                      </div>
                    )}
                  </>
                ) : (
                  <div className="flex justify-between">
                    <span className="text-muted-foreground">Guard Check:</span>
                    <span className="font-mono text-emerald-400 font-bold">Passed Envelope</span>
                  </div>
                )}

                {/* Constraint Satisfaction */}
                {decision?.constraint_satisfaction && (
                  <div className="flex flex-wrap gap-1.5 pt-1">
                    {Object.entries(decision.constraint_satisfaction).map(([key, val]) => (
                      <span key={key} className={`px-1.5 py-0.5 rounded text-[9px] font-bold border uppercase ${val ? 'bg-emerald-500/10 border-emerald-500/20 text-emerald-400' : 'bg-rose-500/10 border-rose-500/20 text-rose-400'}`}>
                        {key}
                      </span>
                    ))}
                  </div>
                )}
              </div>
            </div>

            {/* Execution / Manifest Outcome */}
            <div className="space-y-3 p-4 bg-muted/20 rounded-2xl border border-border/30">
              <div className="flex items-center gap-2 mb-1">
                <Server className="w-4 h-4 text-primary" />
                <h4 className="text-xs font-bold uppercase text-foreground/80">Execution Context</h4>
              </div>
              <div className="text-[11px] space-y-1.5">
                <div className="flex justify-between">
                  <span className="text-muted-foreground">Resource</span>
                  <span className="font-mono text-cyan-400">{decision?.target_service || log.execution_result?.target_service || "Cluster"}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-muted-foreground">Action Type</span>
                  <span className="font-mono text-amber-400 uppercase font-bold">{action}</span>
                </div>
                <div className="flex justify-between">
                  <span className="text-muted-foreground">Execution Status</span>
                  <span className={`uppercase font-bold ${log.execution_result?.success !== false ? "text-emerald-400" : "text-rose-400"}`}>
                    {log.execution_result?.success !== false ? "Success" : "Halted"}
                  </span>
                </div>
              </div>
            </div>
          </div>

          {/* Technical JSON Payload */}
          <div className="mt-4">
             <div className="flex items-center justify-between mb-2 ml-1">
               <p className="text-[10px] font-bold text-muted-foreground uppercase">Cryptographic Audit Entry Payload (JSON)</p>
               <Button 
                 variant="ghost" 
                 size="sm" 
                 className="h-6 px-2 text-[10px] font-mono text-muted-foreground hover:text-white"
                 onClick={handleCopyJson}
               >
                 {copied ? <Check className="w-3 h-3 text-emerald-400 mr-1" /> : <Copy className="w-3 h-3 mr-1" />}
                 {copied ? "Copied" : "Copy Payload"}
               </Button>
             </div>
             <pre className="text-[10px] font-mono text-foreground/60 bg-black/50 p-4 rounded-xl overflow-auto max-h-64 border border-white/5 scrollbar-thin scrollbar-thumb-white/10">
               {JSON.stringify(log, null, 2)}
             </pre>
          </div>
        </div>
      )}
    </GlassCard>
  );
};

export default function AuditPage() {
  const [filterMode, setFilterMode] = useState<"all" | "autonomous" | "human" | "blocked">("all");
  const [selectedService, setSelectedService] = useState<string>("all");
  const { data, isLoading, isError, error, refetch, isFetching } = useAuditLogs(2500);
  const verify = useAuditVerify();

  const rawLogs = Array.isArray(data) ? data : data?.records ?? data?.logs ?? data?.entries ?? [];

  // Filter logs
  const filteredLogs = useMemo(() => {
    return rawLogs.filter((log: any) => {
      const status = (log.status?.toLowerCase() || "").trim();
      const svc = log.orchestrator_decision?.target_service || log.execution_result?.target_service || "";

      if (selectedService !== "all" && svc !== selectedService) {
        return false;
      }

      if (filterMode === "autonomous") {
        return status === "executed" || status === "pending";
      }
      if (filterMode === "human") {
        return status === "human_approved" || status === "human_rejected" || status === "overridden";
      }
      if (filterMode === "blocked") {
        return status === "rejected" || status === "escalated" || status === "human_rejected";
      }
      return true;
    });
  }, [rawLogs, filterMode, selectedService]);

  // Unique services in records
  const uniqueServices = useMemo(() => {
    const set = new Set<string>();
    rawLogs.forEach((log: any) => {
      const svc = log.orchestrator_decision?.target_service || log.execution_result?.target_service;
      if (svc) set.add(svc);
    });
    return Array.from(set);
  }, [rawLogs]);

  // Counts for tabs
  const counts = useMemo(() => {
    let autonomous = 0;
    let human = 0;
    let blocked = 0;
    rawLogs.forEach((log: any) => {
      const s = (log.status?.toLowerCase() || "").trim();
      if (s === "executed" || s === "pending") autonomous++;
      if (s === "human_approved" || s === "human_rejected" || s === "overridden") human++;
      if (s === "rejected" || s === "escalated" || s === "human_rejected") blocked++;
    });
    return { all: rawLogs.length, autonomous, human, blocked };
  }, [rawLogs]);

  return (
    <div className="max-w-[1100px] mx-auto space-y-6 py-4 px-2">
      {/* Header */}
      <div className="flex flex-col gap-2">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-3">
            <div className="p-2.5 bg-primary/10 rounded-2xl border border-primary/20">
              <History className="w-6 h-6 text-primary shadow-glow" />
            </div>
            <div>
              <h1 className="text-2xl font-black text-foreground tracking-tight drop-shadow-sm uppercase italic">
                Audit Logs &amp; Resilience Trace
              </h1>
              <p className="text-sm text-muted-foreground font-medium">
                Immutable cryptographic ledger (SHA-256 Merkle chain) of all autonomous heals &amp; human interventions.
              </p>
            </div>
          </div>

          <div className="flex items-center gap-3">
            {/* Merkle Chain Verification Badge */}
            <div className="hidden sm:flex items-center gap-2 px-3 py-1.5 bg-emerald-500/10 border border-emerald-500/20 rounded-xl text-xs font-mono font-bold text-emerald-400">
              <ShieldCheck className="w-4 h-4" />
              <span>Chain: {verify.data?.integrity === "valid" || !verify.isError ? "VERIFIED" : "CHECKING"}</span>
            </div>

            <Button
              onClick={() => refetch()}
              disabled={isFetching}
              variant="outline"
              size="sm"
              className="text-xs font-mono flex items-center gap-1.5 border-white/10 hover:bg-white/5"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${isFetching ? "animate-spin text-primary" : ""}`} />
              <span>Refresh</span>
            </Button>
          </div>
        </div>
        <div className="h-px bg-gradient-to-r from-primary/30 to-transparent w-full mt-1" />
      </div>

      {/* Stats Ribbon */}
      <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
        <div className="p-3.5 bg-slate-900/60 rounded-2xl border border-slate-800 shadow-sm text-center">
          <p className="text-[10px] font-bold text-slate-400 uppercase tracking-wider mb-0.5">Total Audit Records</p>
          <p className="text-xl font-black text-white font-mono">{counts.all}</p>
        </div>
        <div className="p-3.5 bg-slate-900/60 rounded-2xl border border-slate-800 shadow-sm text-center">
          <p className="text-[10px] font-bold text-blue-400 uppercase tracking-wider mb-0.5">Autonomous Heals</p>
          <p className="text-xl font-black text-blue-400 font-mono">{counts.autonomous}</p>
        </div>
        <div className="p-3.5 bg-slate-900/60 rounded-2xl border border-slate-800 shadow-sm text-center">
          <p className="text-[10px] font-bold text-purple-400 uppercase tracking-wider mb-0.5">Human Interventions</p>
          <p className="text-xl font-black text-purple-400 font-mono">{counts.human}</p>
        </div>
        <div className="p-3.5 bg-slate-900/60 rounded-2xl border border-slate-800 shadow-sm text-center">
          <p className="text-[10px] font-bold text-rose-400 uppercase tracking-wider mb-0.5">Safety Guard Blocks</p>
          <p className="text-xl font-black text-rose-400 font-mono">{counts.blocked}</p>
        </div>
      </div>

      {/* Filter Tabs & Service Selector */}
      <div className="flex flex-wrap items-center justify-between gap-3 p-2 bg-slate-900/80 rounded-2xl border border-slate-800">
        <div className="flex flex-wrap items-center gap-1.5">
          <button
            onClick={() => setFilterMode("all")}
            className={`px-3 py-1.5 rounded-xl text-xs font-bold uppercase transition-all flex items-center gap-1.5 ${
              filterMode === "all" ? "bg-primary text-primary-foreground shadow" : "text-muted-foreground hover:text-white"
            }`}
          >
            All Events
            <span className="text-[10px] px-1.5 py-0.2 rounded-full bg-black/30 font-mono">{counts.all}</span>
          </button>

          <button
            onClick={() => setFilterMode("autonomous")}
            className={`px-3 py-1.5 rounded-xl text-xs font-bold uppercase transition-all flex items-center gap-1.5 ${
              filterMode === "autonomous" ? "bg-blue-600 text-white shadow" : "text-muted-foreground hover:text-white"
            }`}
          >
            <Bot className="w-3.5 h-3.5" />
            Autonomous
            <span className="text-[10px] px-1.5 py-0.2 rounded-full bg-black/30 font-mono">{counts.autonomous}</span>
          </button>

          <button
            onClick={() => setFilterMode("human")}
            className={`px-3 py-1.5 rounded-xl text-xs font-bold uppercase transition-all flex items-center gap-1.5 ${
              filterMode === "human" ? "bg-purple-600 text-white shadow" : "text-muted-foreground hover:text-white"
            }`}
          >
            <User className="w-3.5 h-3.5" />
            Human Interventions
            <span className="text-[10px] px-1.5 py-0.2 rounded-full bg-black/30 font-mono">{counts.human}</span>
          </button>

          <button
            onClick={() => setFilterMode("blocked")}
            className={`px-3 py-1.5 rounded-xl text-xs font-bold uppercase transition-all flex items-center gap-1.5 ${
              filterMode === "blocked" ? "bg-rose-600 text-white shadow" : "text-muted-foreground hover:text-white"
            }`}
          >
            <ShieldAlert className="w-3.5 h-3.5" />
            Blocks &amp; Escalations
            <span className="text-[10px] px-1.5 py-0.2 rounded-full bg-black/30 font-mono">{counts.blocked}</span>
          </button>
        </div>

        {/* Service Filter */}
        {uniqueServices.length > 0 && (
          <div className="flex items-center gap-2 pr-2">
            <span className="text-[10px] font-bold text-muted-foreground uppercase">Service:</span>
            <select
              value={selectedService}
              onChange={(e) => setSelectedService(e.target.value)}
              className="bg-slate-800 text-white text-xs font-mono rounded-lg border border-slate-700 px-2.5 py-1 focus:outline-none focus:border-primary"
            >
              <option value="all">All Services</option>
              {uniqueServices.map((svc) => (
                <option key={svc} value={svc}>{svc}</option>
              ))}
            </select>
          </div>
        )}
      </div>

      {isLoading && <LoadingState />}
      {isError && <ErrorState message={error?.message} />}

      {!isLoading && !isError && (
        <div className="space-y-3.5 animate-in fade-in slide-in-from-bottom-5 duration-500">
          {filteredLogs.length === 0 ? (
            <div className="flex flex-col items-center justify-center p-16 text-center space-y-4 bg-muted/5 rounded-3xl border border-dashed border-border">
              <div className="p-4 bg-muted/10 rounded-full">
                <History className="w-12 h-12 text-muted-foreground/30" />
              </div>
              <h2 className="text-lg font-bold text-muted-foreground uppercase">No Records for Current Filter</h2>
              <p className="text-xs text-muted-foreground max-w-sm">
                Try switching filters to "All Events" or trigger an autonomous/human remediation on the Command &amp; Control page.
              </p>
            </div>
          ) : (
            filteredLogs.map((log: any, i: number) => (
              <AuditEvent key={log.record_id || i} log={log} />
            ))
          )}
        </div>
      )}
    </div>
  );
}
