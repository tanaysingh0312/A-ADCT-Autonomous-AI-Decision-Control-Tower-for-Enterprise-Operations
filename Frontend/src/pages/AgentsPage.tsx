import { cn } from "@/lib/utils";
import { GlassCard } from "@/components/dashboard/GlassCard";
import { Bot, Gauge, AlertTriangle, DollarSign, ShieldCheck, Loader2, Play, Activity, ChevronDown } from "lucide-react";
import { Button } from "@/components/ui/button";
import { useOpsAnalyze, useRiskEvaluate, useCostEvaluate, useCriticValidate, useTelemetry } from "@/hooks/use-api";

interface AgentConfig {
  name: string;
  description: string;
  icon: typeof Bot;
  color: "info" | "destructive" | "warning" | "success";
  hook: () => ReturnType<typeof useOpsAnalyze>;
}

function AgentFullCard({ name, description, icon: Icon, color, hook: useHook }: AgentConfig) {
  const mutation = useHook();
  const telemetry = useTelemetry(0);

  const colorStyles = {
    info: { glow: "info" as const, text: "text-info", bg: "bg-info", border: "border-info/20" },
    destructive: { glow: "destructive" as const, text: "text-destructive", bg: "bg-destructive", border: "border-destructive/20" },
    warning: { glow: "warning" as const, text: "text-warning", bg: "bg-warning", border: "border-warning/20" },
    success: { glow: "success" as const, text: "text-success", bg: "bg-success", border: "border-success/20" },
  };
  const s = colorStyles[color];

  return (
    <GlassCard glow={mutation.data ? s.glow : "none"} className="p-5 space-y-4">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2.5">
          <div className={cn("p-2 rounded-lg bg-muted/50", s.border, "border")}>
            <Icon className={cn("h-4 w-4", s.text)} />
          </div>
          <div>
            <h3 className="text-sm font-semibold text-foreground">{name}</h3>
            <p className="text-[10px] text-muted-foreground">{description}</p>
          </div>
        </div>
        <Button
          size="sm"
          onClick={() => {
            const payload = {
              state_vector: telemetry.data,
              // Add defaults for manual agent evaluation
              action: "scale", 
              target_service: "order-service",
              proposed_action: "scale",
              agent_reasoning: "Manual diagnostic check triggered by operator"
            };
            mutation.mutate(payload);
          }}
          disabled={mutation.isPending || !telemetry.data}
          className="bg-muted border border-border text-foreground hover:bg-accent text-xs font-mono"
        >
          {mutation.isPending ? (
            <Loader2 className="h-3.5 w-3.5 animate-spin" />
          ) : (
            <>
              <Play className="h-3 w-3 mr-1" />
              Run
            </>
          )}
        </Button>
      </div>

      {mutation.isError && (
        <div className="p-2.5 rounded-md bg-destructive/10 border border-destructive/20 text-[11px] font-mono text-destructive">
          {mutation.error?.message}
        </div>
      )}

      {mutation.data && (
        <div className="space-y-4 pt-4 border-t border-white/5">
          <div className="flex items-center gap-2 px-1">
            <Activity className="w-3.5 h-3.5 text-primary animate-pulse" />
            <h4 className="text-[10px] uppercase font-black text-foreground/70 tracking-[0.2em]">Inference Verdict</h4>
          </div>
          
          <div className="grid grid-cols-2 gap-2">
            {[
              { label: "Confidence", val: `${(mutation.data.confidence * 100).toFixed(1)}%`, highlight: true },
              { label: "Compliance", val: mutation.data.compliance_score != null ? `${(mutation.data.compliance_score * 100).toFixed(0)}%` : "100%", color: "text-success" },
              { label: "Risk Score", val: `${(mutation.data.risk * 100).toFixed(1)}%`, color: mutation.data.risk > 0.5 ? "text-destructive" : "text-muted-foreground" },
              { label: "Utility/Gain", val: `+${(mutation.data.utility * 100).toFixed(0)}%`, color: "text-primary" }
            ].map(item => (
              <div key={item.label} className="p-3 bg-black/40 rounded-2xl border border-white/5 flex flex-col gap-1">
                <span className="text-[8px] font-bold text-muted-foreground uppercase tracking-widest">{item.label}</span>
                <span className={cn("text-sm font-black font-mono tracking-tight", item.color ?? "text-foreground")}>{item.val}</span>
              </div>
            ))}
          </div>

          <div className="p-3.5 bg-primary/5 rounded-2xl border border-primary/20">
             <p className="text-[11px] leading-relaxed text-foreground/90 font-medium italic">
                "{mutation.data.reasoning_trace?.split(". ")[0] || "Agent analyzed current cluster state and verified operational safety envelope."}."
             </p>
          </div>

          <details className="group opacity-40 hover:opacity-100 transition-opacity">
            <summary className="text-[9px] font-black cursor-pointer uppercase tracking-widest text-center py-2 text-muted-foreground">
              Technical System Manifest
            </summary>
            <div className="mt-2 animate-in slide-in-from-top-2 duration-300">
               <pre className="text-[9px] font-mono text-primary/80 bg-black/60 p-4 rounded-xl overflow-auto max-h-40 border border-white/5 scrollbar-none">
                 {JSON.stringify(mutation.data, null, 2)}
               </pre>
            </div>
          </details>
        </div>
      )}
    </GlassCard>
  );
}

export default function AgentsPage() {
  const agents: AgentConfig[] = [
    { name: "Ops Agent", description: "Operational analysis & recommendations", icon: Gauge, color: "info", hook: useOpsAnalyze },
    { name: "Risk Agent", description: "Risk evaluation & severity assessment", icon: AlertTriangle, color: "destructive", hook: useRiskEvaluate },
    { name: "Cost Agent", description: "Cost impact & optimization analysis", icon: DollarSign, color: "warning", hook: useCostEvaluate },
    { name: "Critic Agent", description: "Compliance & safety validation", icon: ShieldCheck, color: "success", hook: useCriticValidate },
  ];

  return (
    <div className="max-w-[1200px] mx-auto space-y-5">
      <div>
        <h1 className="text-xl font-bold text-foreground">Agent Control</h1>
        <p className="text-xs text-muted-foreground mt-0.5">Trigger and inspect individual AI agents</p>
      </div>
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4 animate-fade-in">
        {agents.map((a) => (
          <AgentFullCard key={a.name} {...a} />
        ))}
      </div>
    </div>
  );
}
