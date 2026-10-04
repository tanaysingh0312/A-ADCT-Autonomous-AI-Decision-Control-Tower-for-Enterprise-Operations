import { useState } from "react";
import {
  Shield, Play, Loader2, CheckCircle, XCircle, AlertTriangle,
  Zap, Server, History, Crosshair, Brain, Activity, ChevronRight
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { GlassCard } from "@/components/dashboard/GlassCard";
import { ErrorState } from "@/components/dashboard/ErrorState";
import {
  useExecuteAction, useHumanAction, useOrchestrateDecide, useTelemetry, useAuditLogs, useAnomalyStatus,
  useInjectAnomaly, useResetTelemetry
} from "@/hooks/use-api";
import { useDashboardStore } from "@/store/dashboard";
import {
  Dialog,
  DialogContent,
  DialogDescription,
  DialogFooter,
  DialogHeader,
  DialogTitle,
} from "@/components/ui/dialog";

export default function ExecutionPage() {
  const decide = useOrchestrateDecide();
  const execute = useExecuteAction();
  const humanAction = useHumanAction();
  const telemetry = useTelemetry(0);
  const audit = useAuditLogs(2500);
  const anomaly = useAnomalyStatus(3000);
  const { lastDecision, setLastDecision, lastExecution, setLastExecution } = useDashboardStore();
  const [approved, setApproved] = useState<boolean | null>(null);
  const [showOverrideModal, setShowOverrideModal] = useState(false);
  const injectAnomaly = useInjectAnomaly();
  const resetTelemetry = useResetTelemetry();
  const [activeScenario, setActiveScenario] = useState<string | null>(null);

  const handleInject = (scenario: string, target_service: string) => {
    setActiveScenario(scenario);
    injectAnomaly.mutate({ scenario, target_service }, {
      onSuccess: () => {
        setTimeout(() => setActiveScenario(null), 8000);
      }
    });
  };

  const handleReset = () => {
    setActiveScenario(null);
    resetTelemetry.mutate();
  };

  const auditLogs = Array.isArray(audit.data)
    ? audit.data
    : audit.data?.records ?? audit.data?.logs ?? audit.data?.entries ?? [];
  const anomalyCount = anomaly.data?.anomaly_count ?? anomaly.data?.active_anomalies ?? 0;

  const handleDecide = () => {
    if (!telemetry.data) return;
    setApproved(null);
    setLastExecution(null);
    decide.mutate({ state_vector: telemetry.data }, { onSuccess: (data) => setLastDecision(data) });
  };

  const handleExecute = () => {
    if (!lastDecision) return;
    humanAction.mutate(
      { decision: lastDecision, action_type: "approve" },
      { onSuccess: (data) => setLastExecution(data) }
    );
  };

  const handleReject = () => {
    if (!lastDecision) return;
    setApproved(false);
    humanAction.mutate(
      { decision: lastDecision, action_type: "reject", reason: "Operator rejected proposed action in review gate" },
      { onSuccess: (data) => setLastExecution(data) }
    );
  };

  const handleManualOverride = () => {
    if (!lastDecision) return;
    setShowOverrideModal(false);
    setApproved(true);
    humanAction.mutate(
      { decision: lastDecision, action_type: "override", reason: "Operator manual override: Guard bypassed" },
      { onSuccess: (data) => setLastExecution(data) }
    );
  };

  return (
    <div className="max-w-[1400px] mx-auto space-y-6">
      {/* Page Header */}
      <div className="flex items-center gap-3">
        <div className="p-2.5 bg-primary/10 rounded-2xl border border-primary/20">
          <Zap className="w-6 h-6 text-primary" />
        </div>
        <div>
          <h1 className="text-2xl font-black text-foreground tracking-tight uppercase italic">
            Command &amp; Control
          </h1>
          <p className="text-sm text-muted-foreground font-medium">
            Autonomous pipeline oversight — detect, reason, and execute with full visibility.
          </p>
        </div>
      </div>
      <div className="h-px bg-gradient-to-r from-primary/30 to-transparent" />

      {/* Pipeline Status Bar */}
      <div className="flex items-center gap-4 p-4 bg-primary/5 rounded-3xl border border-primary/20">
        <div className="flex-1 flex items-center gap-3">
          <div className="p-2 bg-destructive/20 rounded-xl border border-destructive/30">
            <Crosshair className="w-5 h-5 text-destructive animate-pulse" />
          </div>
          <div>
            <span className="text-[10px] font-bold text-muted-foreground uppercase tracking-widest block">Step 1: Identification</span>
            <span className="text-xs font-black text-foreground uppercase">
              {anomalyCount > 0 ? "Threat Active" : "Scanning Cluster..."}
            </span>
          </div>
        </div>
        <ChevronRight className="w-4 h-4 text-muted-foreground/30 shrink-0" />
        <div className="flex-1 flex items-center gap-3">
          <div className="p-2 bg-info/20 rounded-xl border border-info/30">
            <Brain className="w-5 h-5 text-info" />
          </div>
          <div>
            <span className="text-[10px] font-bold text-muted-foreground uppercase tracking-widest block">Step 2: Reasoning</span>
            <span className="text-xs font-black text-foreground uppercase">
              {lastDecision ? "Decision Ready" : "Agent Analysis..."}
            </span>
          </div>
        </div>
        <ChevronRight className="w-4 h-4 text-muted-foreground/30 shrink-0" />
        <div className="flex-1 flex items-center gap-3">
          <div className="p-2 bg-success/20 rounded-xl border border-success/30">
            <Zap className="w-5 h-5 text-success" />
          </div>
          <div>
            <span className="text-[10px] font-bold text-muted-foreground uppercase tracking-widest block">Step 3: Execution</span>
            <span className="text-xs font-black text-foreground uppercase">
              {lastExecution?.success ? "Action Propagated" : "Control Plane Ready"}
            </span>
          </div>
        </div>
      </div>

      {/* Main Grid */}
      <div className="grid grid-cols-1 lg:grid-cols-4 gap-6">
        {/* Left: 3-Step Manual Control */}
        <div className="lg:col-span-3 space-y-5">

          {/* INTERACTIVE INCIDENT SIMULATOR (Live Demo Panel) */}
          <GlassCard className="p-5 border-primary/30 bg-primary/5 space-y-3">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-3">
                <div className="p-2 bg-destructive/15 rounded-xl border border-destructive/25 text-destructive">
                  <AlertTriangle className="w-5 h-5" />
                </div>
                <div>
                  <h3 className="text-sm font-black uppercase tracking-tight text-foreground flex items-center gap-2">
                    Live Chaos Simulator &amp; Self-Healing Control
                    {activeScenario && (
                      <span className="text-[10px] bg-destructive/20 text-destructive px-2 py-0.5 rounded-full font-mono font-bold animate-pulse">
                        {activeScenario.toUpperCase()} ACTIVE
                      </span>
                    )}
                  </h3>
                  <p className="text-[11px] text-muted-foreground font-medium">
                    Inject production failure anomalies to test multi-agent reasoning, deterministic guardrails, and autonomous self-healing.
                  </p>
                </div>
              </div>
              <Button
                onClick={handleReset}
                disabled={resetTelemetry.isPending}
                size="sm"
                variant="outline"
                className="text-xs font-mono border-success/30 text-success hover:bg-success/10"
              >
                {resetTelemetry.isPending ? <Loader2 className="h-3.5 w-3.5 animate-spin mr-1" /> : <CheckCircle className="h-3.5 w-3.5 mr-1" />}
                Reset to Nominal
              </Button>
            </div>

            <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 pt-2">
              <Button
                onClick={() => handleInject("cpu_saturation", "order-service")}
                disabled={injectAnomaly.isPending}
                size="sm"
                variant="outline"
                className="text-xs font-mono font-bold flex items-center justify-start gap-2 bg-slate-900 text-white hover:bg-slate-800 border-slate-700 hover:border-red-500/50 py-2.5 px-3 rounded-xl shadow-sm transition-all"
              >
                <div className="w-2.5 h-2.5 rounded-full bg-red-500 animate-ping" />
                <span className="truncate">CPU Saturation (order)</span>
              </Button>

              <Button
                onClick={() => handleInject("memory_leak", "user-service")}
                disabled={injectAnomaly.isPending}
                size="sm"
                variant="outline"
                className="text-xs font-mono font-bold flex items-center justify-start gap-2 bg-slate-900 text-white hover:bg-slate-800 border-slate-700 hover:border-amber-500/50 py-2.5 px-3 rounded-xl shadow-sm transition-all"
              >
                <div className="w-2.5 h-2.5 rounded-full bg-amber-500 animate-ping" />
                <span className="truncate">Memory Leak (user)</span>
              </Button>

              <Button
                onClick={() => handleInject("cascade_failure", "payment-service")}
                disabled={injectAnomaly.isPending}
                size="sm"
                variant="outline"
                className="text-xs font-mono font-bold flex items-center justify-start gap-2 bg-slate-900 text-white hover:bg-slate-800 border-slate-700 hover:border-purple-500/50 py-2.5 px-3 rounded-xl shadow-sm transition-all"
              >
                <div className="w-2.5 h-2.5 rounded-full bg-purple-500 animate-ping" />
                <span className="truncate">Cascade Ripple (payment)</span>
              </Button>

              <Button
                onClick={() => handleInject("db_bottleneck", "db-proxy")}
                disabled={injectAnomaly.isPending}
                size="sm"
                variant="outline"
                className="text-xs font-mono font-bold flex items-center justify-start gap-2 bg-slate-900 text-white hover:bg-slate-800 border-slate-700 hover:border-blue-500/50 py-2.5 px-3 rounded-xl shadow-sm transition-all"
              >
                <div className="w-2.5 h-2.5 rounded-full bg-blue-500 animate-ping" />
                <span className="truncate">DB Bottleneck (proxy)</span>
              </Button>
            </div>
          </GlassCard>

          {/* STEP 1 */}
          <GlassCard className="p-5 space-y-3">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-3">
                <div className="flex items-center justify-center w-8 h-8 rounded-full bg-primary/15 text-primary text-sm font-black border border-primary/20">
                  1
                </div>
                <div>
                  <h3 className="text-sm font-black uppercase tracking-tight text-foreground">Generate Recommendation</h3>
                  <p className="text-[10px] text-muted-foreground">Orchestrator analyses live telemetry and runs agent pipeline</p>
                </div>
              </div>
              <Button onClick={handleDecide} disabled={decide.isPending || !telemetry.data} size="sm" className="font-mono text-xs">
                {decide.isPending ? <Loader2 className="h-3.5 w-3.5 animate-spin mr-1.5" /> : <Shield className="h-3.5 w-3.5 mr-1.5" />}
                {decide.isPending ? "Analysing..." : "Get Recommendation"}
              </Button>
            </div>
            {decide.isError && <ErrorState message={decide.error?.message} />}
          </GlassCard>

          {/* STEP 2: Decision Review */}
          {lastDecision && (
            <GlassCard className="p-5 space-y-4 animate-in fade-in slide-in-from-bottom-3 duration-500">
              <div className="flex items-center gap-3">
                <div className="flex items-center justify-center w-8 h-8 rounded-full bg-info/15 text-info text-sm font-black border border-info/20">2</div>
                <div>
                  <h3 className="text-sm font-black uppercase tracking-tight text-foreground">Review &amp; Approve</h3>
                  <p className="text-[10px] text-muted-foreground">Human-in-the-loop decision gate</p>
                </div>
              </div>

              {/* Decision Summary Card */}
              <div className="flex flex-col gap-4 p-6 bg-slate-900 text-white rounded-2xl border border-slate-800 shadow-xl">
                <div className="flex items-center justify-between border-b border-slate-800 pb-3">
                  <span className="text-[10px] uppercase font-bold text-slate-400 tracking-widest">Decision Summary</span>
                  <span className="text-[10px] font-mono text-blue-400">ID: {lastDecision.decision_id?.split("-")[0] ?? "—"}</span>
                </div>
                <div className="grid grid-cols-2 gap-6">
                  <div className="space-y-1">
                    <p className="text-[10px] text-slate-400 uppercase font-bold tracking-wider">Recommended Action</p>
                    <div className="flex items-center gap-2.5">
                      <div className="p-2 bg-blue-500/20 text-blue-400 rounded-xl border border-blue-500/30">
                        <Zap className="w-5 h-5" />
                      </div>
                      <p className="text-3xl font-black uppercase tracking-tight text-white">{lastDecision.action}</p>
                    </div>
                  </div>
                  <div className="space-y-1 text-right">
                    <p className="text-[10px] text-slate-400 uppercase font-bold tracking-wider">Target Resource</p>
                    <div className="flex items-center gap-2.5 justify-end">
                      <p className="text-3xl font-black tracking-tight text-cyan-400 uppercase">{lastDecision.target_service}</p>
                      <div className="p-2 bg-cyan-500/20 text-cyan-400 rounded-xl border border-cyan-500/30">
                        <Server className="w-5 h-5" />
                      </div>
                    </div>
                  </div>
                </div>
                {lastDecision.reasoning && (
                  <div className="p-3.5 bg-slate-800/80 rounded-xl border border-slate-700/60">
                    <p className="text-[11px] leading-relaxed text-slate-200 italic font-medium">
                      "{lastDecision.reasoning.split(". ")[0]}."
                    </p>
                  </div>
                )}
              </div>

              {/* Guard Result */}
              {lastDecision.guard_result != null && (
                <div className={`flex items-center gap-2 p-3 rounded-xl border text-xs font-bold uppercase ${
                  lastDecision.guard_result === "approved" || lastDecision.guard_result === true
                    ? "bg-success/10 border-success/30 text-success"
                    : "bg-destructive/10 border-destructive/30 text-destructive"
                }`}>
                  <Shield className="h-4 w-4" />
                  {lastDecision.guard_result === "approved" || lastDecision.guard_result === true
                    ? "Security Guard: Approved — Action cleared for execution"
                    : `Security Guard: Rejected — ${lastDecision.guard_reason ?? "Policy constraint violated"}`}
                </div>
              )}

              {/* Approval Buttons */}
              <div className="flex gap-3">
                <Button
                  onClick={() => setApproved(true)}
                  variant={approved === true ? "default" : "outline"}
                  size="sm"
                  className={approved === true ? "bg-success hover:bg-success/90 text-success-foreground" : ""}
                >
                  <CheckCircle className="h-3.5 w-3.5 mr-1.5" /> Approve &amp; Continue
                </Button>
                <Button 
                  onClick={handleReject} 
                  disabled={humanAction.isPending} 
                  variant={approved === false ? "destructive" : "outline"} 
                  size="sm"
                >
                  {humanAction.isPending ? <Loader2 className="h-3.5 w-3.5 animate-spin mr-1.5" /> : <XCircle className="h-3.5 w-3.5 mr-1.5" />}
                  Reject
                </Button>
                <Button
                  onClick={() => setShowOverrideModal(true)}
                  variant="outline"
                  size="sm"
                  className="ml-auto border-warning/30 text-warning hover:bg-warning/10"
                >
                  <AlertTriangle className="h-3.5 w-3.5 mr-1.5" /> Manual Override
                </Button>
              </div>
            </GlassCard>
          )}

          {/* Rejected state */}
          {approved === false && (
            <GlassCard glow="destructive" className="p-4 animate-in fade-in duration-300">
              <p className="text-sm font-bold text-destructive flex items-center gap-2 uppercase">
                <XCircle className="h-4 w-4" /> Decision rejected by operator — recorded to audit trail.
              </p>
            </GlassCard>
          )}

          {/* STEP 3 */}
          {approved === true && lastDecision && (
            <GlassCard glow="success" className="p-5 space-y-4 animate-in fade-in slide-in-from-bottom-3 duration-500">
              <div className="flex items-center justify-between">
                <div className="flex items-center gap-3">
                  <div className="flex items-center justify-center w-8 h-8 rounded-full bg-success/15 text-success text-sm font-black border border-success/20">3</div>
                  <div>
                    <h3 className="text-sm font-black uppercase tracking-tight text-foreground">Execute Action</h3>
                    <p className="text-[10px] text-muted-foreground">Human-approved change — propagate to control plane</p>
                  </div>
                </div>
                <Button 
                  onClick={handleExecute} 
                  disabled={humanAction.isPending} 
                  size="sm" 
                  className="bg-success hover:bg-success/90 text-success-foreground font-mono text-xs"
                >
                  {humanAction.isPending ? <Loader2 className="h-3.5 w-3.5 animate-spin mr-1.5" /> : <Play className="h-3.5 w-3.5 mr-1.5" />}
                  {humanAction.isPending ? "Executing..." : "Execute Now"}
                </Button>
              </div>
              {humanAction.isError && <ErrorState message={humanAction.error?.message} />}
            </GlassCard>
          )}

          {/* Execution Result */}
          {lastExecution && (
            <div className={`flex flex-col gap-5 p-6 rounded-3xl border-2 shadow-2xl animate-in fade-in slide-in-from-bottom-5 duration-500 ${
              lastExecution.success ? "bg-success/10 border-success/30" : "bg-destructive/10 border-destructive/30"
            }`}>
              <div className="flex items-center gap-4">
                <div className={`p-4 rounded-2xl shadow-lg border-2 ${
                  lastExecution.success ? "bg-success/20 border-success/40 text-success" : "bg-destructive/20 border-destructive/40 text-destructive"
                }`}>
                  {lastExecution.success ? <CheckCircle className="w-10 h-10" /> : <XCircle className="w-10 h-10" />}
                </div>
                <div className="flex-1">
                  <p className="text-[10px] font-bold uppercase tracking-[0.2em] opacity-50 mb-1">Execution Outcome</p>
                  <h4 className="text-2xl font-black uppercase text-foreground">
                    {lastExecution.success ? "Action Succeeded" : "Action Failed"}
                  </h4>
                </div>
              </div>

              <div className="p-4 bg-black/40 rounded-2xl border border-white/5">
                <p className="text-sm font-bold text-foreground/90 leading-relaxed">
                  {lastExecution.message || "Action successfully propagated to the control plane."}
                </p>
              </div>

              <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
                {[
                  { label: "Impact Level", value: "HIGH", color: "text-primary" },
                  { label: "Duration", value: `${lastExecution.duration_ms ?? 0}ms` },
                  { label: "Execution ID", value: lastExecution.execution_id?.split("-")[0] ?? "—", mono: true },
                  { label: "Checksum", value: lastExecution.checksum?.substring(0, 8) ?? "—", mono: true },
                ].map(({ label, value, color, mono }) => (
                  <div key={label} className="bg-white/5 p-3 rounded-xl border border-white/5 text-center">
                    <p className="text-[9px] uppercase font-bold text-muted-foreground mb-1">{label}</p>
                    <p className={`text-xs font-black ${color ?? "text-foreground"} ${mono ? "font-mono" : ""}`}>{value}</p>
                  </div>
                ))}
              </div>

              <details className="opacity-50 hover:opacity-100 transition-opacity">
                <summary className="text-[10px] font-bold cursor-pointer uppercase tracking-widest text-center py-2">
                  Toggle Technical Manifest
                </summary>
                <pre className="text-[9px] font-mono text-foreground/60 bg-black/40 p-4 rounded-xl mt-2 overflow-auto max-h-40 border border-white/5">
                  {JSON.stringify(lastExecution, null, 2)}
                </pre>
              </details>
            </div>
          )}
        </div>

        {/* Right Sidebar: Autonomous Proof */}
        <div className="space-y-4">
          <div className="p-4 bg-success/5 rounded-3xl border border-success/20 h-fit">
            <div className="flex items-center gap-2 mb-4">
              <div className="p-1.5 bg-success/20 rounded-lg">
                <Activity className="w-4 h-4 text-success animate-pulse" />
              </div>
              <h3 className="text-xs font-black uppercase tracking-widest text-foreground">Live Autonomous Feed</h3>
            </div>

            <div className="space-y-2.5">
              {auditLogs.slice(0, 6).length === 0 ? (
                <div className="p-6 text-center border border-dashed border-white/10 rounded-2xl">
                  <Activity className="w-6 h-6 mx-auto mb-2 text-muted-foreground/30" />
                  <p className="text-[10px] text-muted-foreground italic">Awaiting operational cycles...</p>
                </div>
              ) : (
                auditLogs.slice(0, 6).map((log: any, i: number) => {
                  const status = (log.status || "executed").toLowerCase();
                  const isHuman = status.includes("human") || status === "overridden";
                  const badgeColor = status === "human_approved" ? "bg-emerald-500/20 text-emerald-400 border-emerald-500/40" :
                    status === "human_rejected" ? "bg-rose-500/20 text-rose-400 border-rose-500/40" :
                    status === "overridden" ? "bg-amber-500/20 text-amber-400 border-amber-500/40" :
                    status === "rejected" ? "bg-red-500/20 text-red-400 border-red-500/40" :
                    status === "escalated" ? "bg-yellow-500/20 text-yellow-400 border-yellow-500/40" :
                    "bg-primary/20 text-primary border-primary/40";
                  const badgeText = status === "human_approved" ? "Human Approved" :
                    status === "human_rejected" ? "Human Rejected" :
                    status === "overridden" ? "Manual Override" :
                    status === "rejected" ? "Guard Blocked" :
                    status === "escalated" ? "Escalated" :
                    "Autonomous";
                  return (
                    <div key={log.record_id || i} className="p-3 bg-black/40 rounded-2xl border border-white/5 hover:border-primary/30 transition-colors">
                      <div className="flex items-center justify-between mb-1.5">
                        <span className={`text-[8px] font-black px-2 py-0.5 rounded-full border uppercase tracking-wider ${badgeColor}`}>
                          {badgeText}
                        </span>
                        <span className="text-[8px] text-muted-foreground font-mono">
                          {log.timestamp ? new Date(log.timestamp).toLocaleTimeString() : ""}
                        </span>
                      </div>
                      <p className="text-[10px] font-bold text-foreground leading-tight uppercase">
                        {log.orchestrator_decision ? `${log.orchestrator_decision.action} on ${log.orchestrator_decision.target_service}` : (log.error || "Execution Cycle")}
                      </p>
                      {log.error && (
                        <p className="text-[9px] text-muted-foreground line-clamp-1 mt-0.5 font-medium">
                          {log.error}
                        </p>
                      )}
                    </div>
                  );
                })
              )}
            </div>
          </div>

          <GlassCard className="p-4">
            <div className="flex items-center gap-2 mb-2">
              <History className="w-4 h-4 text-primary" />
              <h3 className="text-xs font-black uppercase tracking-widest text-foreground">Guard Verification</h3>
            </div>
            <p className="text-[10px] text-muted-foreground leading-relaxed">
              Every action — manual or autonomous — is verified by the Deterministic Safety Guard before propagation to the cluster.
            </p>
          </GlassCard>
        </div>
      </div>

      {/* Manual Override Modal */}
      <Dialog open={showOverrideModal} onOpenChange={setShowOverrideModal}>
        <DialogContent className="glass-card border-warning/30">
          <DialogHeader>
            <DialogTitle className="flex items-center gap-2 text-foreground">
              <AlertTriangle className="h-5 w-5 text-warning" />
              Manual Override Confirmation
            </DialogTitle>
            <DialogDescription className="text-muted-foreground">
              You are about to bypass safety guards and force-approve this decision.
              This action will be permanently logged in the audit trail.
            </DialogDescription>
          </DialogHeader>
          <DialogFooter className="gap-2">
            <Button variant="outline" onClick={() => setShowOverrideModal(false)}>Cancel</Button>
            <Button onClick={handleManualOverride} className="bg-warning text-warning-foreground hover:bg-warning/90">
              Confirm Override
            </Button>
          </DialogFooter>
        </DialogContent>
      </Dialog>
    </div>
  );
}
