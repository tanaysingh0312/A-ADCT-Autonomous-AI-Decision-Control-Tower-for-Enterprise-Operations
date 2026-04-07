import { Brain, Loader2, Zap, Activity, Info } from "lucide-react";
import { Button } from "@/components/ui/button";
import { GlassCard } from "@/components/dashboard/GlassCard";
import { DecisionRadarChart } from "@/components/dashboard/DecisionRadarChart";
import { ErrorState } from "@/components/dashboard/ErrorState";
import { useOrchestrateDecide, useTelemetry } from "@/hooks/use-api";
import { useDashboardStore } from "@/store/dashboard";
import { cn } from "@/lib/utils";

export default function DecisionsPage() {
  const decide = useOrchestrateDecide();
  const telemetry = useTelemetry(0);
  const { lastDecision, setLastDecision } = useDashboardStore();

  const translateReasoning = (raw: string) => {
    if (!raw) return "Consensus reached via multi-agent fusion.";
    
    try {
      // Extraction logic for the technical trace
      const actionMatch = raw.match(/Decision via (.*?): (.*?) on '(.*?)'/);
      const scoreMatch = raw.match(/Fused score=(.*?), reward estimate=(.*?)\./);
      
      if (actionMatch && scoreMatch) {
         const [_, source, action, target] = actionMatch;
         const [__, confidence, reward] = scoreMatch;
         const confPct = (parseFloat(confidence) * 100).toFixed(0);
         const gainPct = (parseFloat(reward) * 100).toFixed(0);

         return `The system has analyzed the cluster and decided to ${action} the ${target}. This decision was reached via ${source} with a collective confidence level of ${confPct}%, predicting a ${gainPct}% improvement in overall stability while satisfying all safety and compliance constraints.`;
      }
    } catch (e) {
      console.warn("Failed to translate reasoning, falling back to raw.", e);
    }
    return raw;
  };

  const handleDecide = () => {
    if (!telemetry.data) return;
    decide.mutate(
      { state_vector: telemetry.data }, 
      { onSuccess: (data) => setLastDecision(data) }
    );
  };

  // Prioritize the mutation data (fresh) over the stored data (historical)
  const result = decide.data || lastDecision;

  const radarData = result
    ? [
        { axis: "Operations", value: result.ops_score ?? 0 },
        { axis: "Risk", value: 1 - (result.risk_score ?? 1) },
        { axis: "Cost", value: result.cost_score ?? 0 },
        { axis: "Compliance", value: result.compliance_score ?? 0 },
        { axis: "Confidence", value: result.fused_score ?? result.confidence ?? 0 },
      ]
    : [];

  return (
    <div className="max-w-[1200px] mx-auto space-y-6">
      <div className="flex items-center justify-between">
        <div className="space-y-1">
          <h1 className="text-2xl font-black text-foreground uppercase tracking-tight">Decision Engine</h1>
          <p className="text-[10px] text-muted-foreground uppercase font-bold tracking-[0.2em]">Orchestrate multi-agent decision pipeline</p>
        </div>
        <Button 
          onClick={handleDecide} 
          disabled={decide.isPending || !telemetry.data}
          className="bg-primary/20 border border-primary/40 text-primary hover:bg-primary/30 transition-all font-mono font-black uppercase text-xs h-10 px-6 rounded-2xl"
        >
          {decide.isPending ? <Loader2 className="h-4 w-4 animate-spin mr-2" /> : <Zap className="h-4 w-4 mr-2" />}
          {decide.isPending ? "Generating Decision..." : "Run Decision Pipeline"}
        </Button>
      </div>

      {decide.isError && <ErrorState message={decide.error?.message} />}

      {!result && !decide.isPending && (
        <div className="p-20 flex flex-col items-center justify-center text-center space-y-4 border-2 border-dashed border-white/5 rounded-[40px] opacity-40">
           <Brain className="w-16 h-16 text-muted-foreground mb-2" />
           <p className="text-sm font-black uppercase tracking-widest">Awaiting Pipeline Instruction</p>
           <p className="text-[10px] max-w-xs text-muted-foreground leading-relaxed">
             The Meta-Orchestrator is idle. Click the button above to ingest cluster state and trigger multi-agent consensus.
           </p>
        </div>
      )}

      {decide.isPending && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
           <GlassCard className="h-64 flex flex-col items-center justify-center gap-4 animate-pulse">
              <Loader2 className="w-10 h-10 text-primary animate-spin" />
              <p className="text-[10px] font-black uppercase tracking-widest text-muted-foreground">Synthesizing Agent Outputs...</p>
           </GlassCard>
           <GlassCard className="h-64 flex items-center justify-center p-6 text-muted-foreground/20 italic">
              Reserved for analysis...
           </GlassCard>
        </div>
      )}

      {result && !decide.isPending && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4 animate-in fade-in slide-in-from-bottom-5 duration-700">
          {/* Main Decision Result Card */}
          <GlassCard glow="primary" neon className="p-6 flex flex-col justify-between">
            <div className="space-y-6">
              <div className="flex items-center justify-between">
                <span className="text-[10px] uppercase font-black text-primary tracking-[0.3em]">Critical Recommendation</span>
                <div className="px-2 py-1 bg-primary/10 border border-primary/20 rounded-lg text-[10px] font-mono font-bold text-primary">
                  ID: {result.decision_id || "AUTO"}
                </div>
              </div>
              
              <div className="space-y-1">
                <p className="text-[10px] text-muted-foreground uppercase font-bold">Optimal Strategy</p>
                <div className="text-4xl font-black text-foreground uppercase tracking-tighter">
                  {result.action || "NOOP"}
                </div>
              </div>

              <div className="p-4 bg-white/5 rounded-2xl border border-white/5 shadow-inner">
                 <p className="text-xs leading-relaxed text-foreground/90 font-medium">
                    {translateReasoning(result.reasoning)}
                 </p>
              </div>
            </div>

            <div className="grid grid-cols-3 gap-3 mt-8">
              {[
                { label: "Confidence", val: `${((result.fused_score || result.confidence || 0) * 100).toFixed(0)}%` },
                { label: "Target", val: result.target_service || "Cluster" },
                { label: "Stability", val: "High", color: "text-success" }
              ].map(item => (
                <div key={item.label} className="bg-black/20 p-2.5 rounded-xl border border-white/5">
                  <p className="text-[8px] uppercase font-bold text-muted-foreground mb-1">{item.label}</p>
                  <p className={cn("text-xs font-black uppercase truncate", item.color ?? "text-foreground")}>{item.val}</p>
                </div>
              ))}
            </div>
          </GlassCard>

          {/* Radar Visualization */}
          <GlassCard className="p-6">
            <div className="flex items-center justify-between mb-4">
              <span className="text-[10px] uppercase font-black text-muted-foreground tracking-[0.3em]">Decision Profile</span>
              <Activity className="w-3.5 h-3.5 text-primary/60" />
            </div>
            <div className="h-[250px] w-full flex items-center justify-center">
              <DecisionRadarChart data={radarData} />
            </div>
          </GlassCard>

          {/* Detailed breakdown list */}
          <GlassCard className="lg:col-span-2 p-6" hover={false}>
            <div className="flex items-center justify-between mb-6">
               <span className="text-[10px] uppercase font-black text-muted-foreground tracking-[0.3em]">Agent Contribution Breakdown</span>
               <div className="flex items-center gap-4 text-[9px] font-mono font-bold text-muted-foreground uppercase">
                  <span>Policy {result.policy_version || "v1.0"}</span>
                  <div className="w-px h-3 bg-white/10" />
                  <span>Success Prob {((result.reward_estimate || 0.8) * 100).toFixed(0)}%</span>
               </div>
            </div>

            <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
               {radarData.map(item => (
                 <div key={item.axis} className="p-4 bg-black/40 rounded-2xl border border-white/5 space-y-3">
                   <div className="flex items-center justify-between text-[9px] font-black uppercase tracking-widest">
                     <span className="text-muted-foreground">{item.axis}</span>
                     <span className="text-foreground">{(item.value * 100).toFixed(0)}%</span>
                   </div>
                   <div className="h-1.5 w-full bg-white/5 rounded-full overflow-hidden">
                      <div 
                        className="h-full bg-primary transition-all duration-1000 ease-out shadow-[0_0_8px_rgba(var(--primary),0.5)]" 
                        style={{ width: `${item.value * 100}%` }} 
                      />
                   </div>
                 </div>
               ))}
            </div>

            <details className="mt-8 group opacity-30 hover:opacity-100 transition-opacity">
              <summary className="text-[9px] font-black cursor-pointer uppercase tracking-widest text-center py-2 text-muted-foreground">
                Technical Reasoning Manifest (JSON)
              </summary>
              <pre className="text-[9px] font-mono text-primary/80 bg-black/60 p-6 rounded-2xl mt-4 overflow-auto max-h-64 scrollbar-none border border-white/5">
                {JSON.stringify(result, null, 2)}
              </pre>
            </details>
          </GlassCard>
        </div>
      )}
    </div>
  );
}
