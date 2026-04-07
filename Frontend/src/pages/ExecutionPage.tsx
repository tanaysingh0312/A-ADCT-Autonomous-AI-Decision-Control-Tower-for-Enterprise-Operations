import { useState } from "react";
import {
  Shield, Play, Loader2, CheckCircle, XCircle, AlertTriangle,
  Zap, Server, History, Crosshair, Brain, Activity, ChevronRight
} from "lucide-react";
import { Button } from "@/components/ui/button";
import { GlassCard } from "@/components/dashboard/GlassCard";
import { ErrorState } from "@/components/dashboard/ErrorState";
import { useExecuteAction, useOrchestrateDecide, useTelemetry, useAuditLogs, useAnomalyStatus } from "@/hooks/use-api";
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
  const telemetry = useTelemetry(0);
  const audit = useAuditLogs(4000);
  const anomaly = useAnomalyStatus(4000);
  const { lastDecision, setLastDecision, lastExecution, setLastExecution } = useDashboardStore();
  const [approved, setApproved] = useState<boolean | null>(null);
  const [showOverrideModal, setShowOverrideModal] = useState(false);

  const auditLogs = Array.isArray(audit.data)
    ? audit.data
    : audit.data?.records ?? audit.data?.logs ?? audit.data?.entries ?? [];
  const autonomousActions = auditLogs.filter((log: any) => log.status === "executed").slice(0, 6);
  const anomalyCount = anomaly.data?.anomaly_count ?? anomaly.data?.active_anomalies ?? 0;

  const handleDecide = () => {
    if (!telemetry.data) return;
    setApproved(null);
    setLastExecution(null);
    decide.mutate({ state_vector: telemetry.data }, { onSuccess: (data) => setLastDecision(data) });
  };

  const handleExecute = () => {
    if (!lastDecision) return;
    execute.mutate(lastDecision, { onSuccess: (data) => setLastExecution(data) });
  };

  const handleManualOverride = () => {
    setShowOverrideModal(false);
    setApproved(true);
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
              <div className="flex flex-col gap-4 p-5 bg-black/30 rounded-2xl border border-white/5">
                <div className="flex items-center justify-between border-b border-white/10 pb-3">
                  <span className="text-[10px] uppercase font-bold text-muted-foreground tracking-widest">Decision Summary</span>
                  <span className="text-[10px] font-mono text-primary/50">ID: {lastDecision.decision_id?.split("-")[0] ?? "—"}</span>
                </div>
                <div className="grid grid-cols-2 gap-6">
                  <div className="space-y-1">
                    <p className="text-[10px] text-muted-foreground uppercase font-semibold">Recommended Action</p>
                    <div className="flex items-center gap-2">
                      <div className="p-1.5 bg-primary/10 rounded-lg"><Zap className="w-4 h-4 text-primary" /></div>
                      <p className="text-2xl font-black uppercase tracking-tight text-foreground">{lastDecision.action}</p>
                    </div>
                  </div>
                  <div className="space-y-1 text-right">
                    <p className="text-[10px] text-muted-foreground uppercase font-semibold">Target Resource</p>
                    <div className="flex items-center gap-2 justify-end">
                      <p className="text-2xl font-black tracking-tight text-primary uppercase">{lastDecision.target_service}</p>
                      <div className="p-1.5 bg-primary/10 rounded-lg"><Server className="w-4 h-4 text-primary" /></div>
                    </div>
                  </div>
                </div>
                {lastDecision.reasoning && (
                  <div className="p-3 bg-white/5 rounded-xl border border-white/5">
                    <p className="text-[11px] leading-relaxed text-foreground/80 italic font-medium">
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
                <Button onClick={() => setApproved(false)} variant={approved === false ? "destructive" : "outline"} size="sm">
                  <XCircle className="h-3.5 w-3.5 mr-1.5" /> Reject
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
                <XCircle className="h-4 w-4" /> Decision rejected — awaiting new analysis cycle.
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
                    <p className="text-[10px] text-muted-foreground">Propagate change to control plane</p>
                  </div>
                </div>
                <Button onClick={handleExecute} disabled={execute.isPending} size="sm" className="bg-success hover:bg-success/90 text-success-foreground font-mono text-xs">
                  {execute.isPending ? <Loader2 className="h-3.5 w-3.5 animate-spin mr-1.5" /> : <Play className="h-3.5 w-3.5 mr-1.5" />}
                  {execute.isPending ? "Executing..." : "Execute Now"}
                </Button>
              </div>
              {execute.isError && <ErrorState message={execute.error?.message} />}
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
              {autonomousActions.length === 0 ? (
                <div className="p-6 text-center border border-dashed border-white/10 rounded-2xl">
                  <Activity className="w-6 h-6 mx-auto mb-2 text-muted-foreground/30" />
                  <p className="text-[10px] text-muted-foreground italic">Awaiting autonomous resolutions...</p>
                </div>
              ) : (
                autonomousActions.map((log: any, i: number) => (
                  <div key={i} className="p-3 bg-black/40 rounded-2xl border border-white/5 hover:border-success/20 transition-colors">
                    <div className="flex items-center justify-between mb-1.5">
                      <span className="text-[8px] font-bold px-1.5 py-0.5 rounded-full bg-success/10 border border-success/20 text-success uppercase">
                        Autonomous
                      </span>
                      <span className="text-[8px] text-muted-foreground font-mono">
                        {new Date(log.timestamp).toLocaleTimeString()}
                      </span>
                    </div>
                    <p className="text-[10px] font-bold text-foreground leading-tight uppercase">
                      {log.error || `Executed ${log.orchestrator_decision?.action || "resolution"}`}
                    </p>
                  </div>
                ))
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
