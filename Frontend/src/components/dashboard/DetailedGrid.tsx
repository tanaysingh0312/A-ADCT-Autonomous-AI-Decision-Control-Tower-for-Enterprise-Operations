import { cn } from "@/lib/utils";
import { 
  Activity, 
  Cpu, 
  Database, 
  Layers, 
  ShieldCheck, 
  AlertCircle
} from "lucide-react";
import { GlassCard } from "./GlassCard";
import { useTelemetry } from "@/hooks/use-api";

export function DetailedGrid() {
  const telemetry = useTelemetry();
  
  // Defensive guard: Ensure telemetry and services exist
  if (!telemetry?.data?.services || typeof telemetry.data.services !== 'object') {
    return (
      <div className="p-8 text-center border-2 border-dashed border-slate-200 rounded-3xl opacity-50">
        <Activity className="w-8 h-8 mx-auto mb-2 text-slate-300" />
        <p className="text-[10px] font-black uppercase tracking-widest text-slate-400">Awaiting Service Stream...</p>
      </div>
    );
  }

  const services = Object.entries(telemetry.data.services).map(([name, m]: [string, any]) => ({
    name: name || "Unknown",
    status: (m?.error_rate > 5 || m?.latency_p99 > 1000) ? "degraded" : "healthy",
    cpu: m?.cpu_usage ?? 0,
    memory: m?.memory_usage ?? 0,
    latency_p99: m?.latency_p99 ?? 0,
    error_rate: m?.error_rate ?? 0,
    request_rate: m?.request_rate ?? 0
  }));

  if (services.length === 0) {
    return (
      <div className="p-8 text-center border-2 border-dashed border-slate-200 rounded-3xl opacity-50">
        <Activity className="w-8 h-8 mx-auto mb-2 text-slate-300" />
        <p className="text-[10px] font-black uppercase tracking-widest text-slate-400">No Services Detected</p>
      </div>
    );
  }

  return (
    <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4 gap-4 animate-fade-in">
      {services.map((svc) => (
        <GlassCard key={svc.name} className="p-0 overflow-hidden flex flex-col h-full border-slate-200 bg-white">
          <div className="p-4 flex-1 space-y-4">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2.5">
                <div className={cn(
                  "p-2 rounded-lg border",
                  svc.status === "healthy" ? "bg-emerald-50 border-emerald-100 text-emerald-600" : "bg-red-50 border-red-100 text-red-600"
                )}>
                  <Layers className="h-4 w-4" />
                </div>
                <div className="overflow-hidden">
                  <h4 className="text-[11px] font-black text-slate-900 uppercase tracking-tighter truncate w-32">{svc.name}</h4>
                  <div className="flex items-center gap-1.5">
                    <div className={cn("w-1.5 h-1.5 rounded-full", svc.status === "healthy" ? "bg-emerald-500" : "bg-red-500 animate-pulse")} />
                    <span className={cn("text-[8px] font-black uppercase tracking-widest", svc.status === "healthy" ? "text-emerald-600" : "text-red-600")}>
                      {svc.status}
                    </span>
                  </div>
                </div>
              </div>
            </div>

            <div className="grid grid-cols-2 gap-3 pt-2">
               <Metric label="CPU" value={(svc.cpu || 0).toFixed(1)} unit="%" icon={Cpu} />
               <Metric label="MEM" value={(svc.memory || 0).toFixed(1)} unit="%" icon={Database} />
               <Metric label="LAT" value={(svc.latency_p99 || 0).toFixed(0)} unit="ms" icon={Activity} />
               <Metric label="ERR" value={(svc.error_rate || 0).toFixed(2)} unit="%" icon={AlertCircle} />
            </div>
          </div>
          
          <div className="bg-slate-50/50 p-2 px-4 border-t border-slate-100 flex items-center justify-between">
             <div className="flex flex-col">
                <span className="text-[7px] text-slate-400 uppercase font-black tracking-widest leading-none">Throughput</span>
                <span className="text-[10px] font-mono font-black text-slate-600">{(svc.request_rate || 0).toFixed(0)} req/s</span>
             </div>
             <ShieldCheck className="h-3.5 w-3.5 text-slate-300" />
          </div>
        </GlassCard>
      ))}
    </div>
  );
}

function Metric({ label, value, unit, icon: Icon }: any) {
  return (
    <div className="space-y-1">
      <div className="flex items-center gap-1.5">
         <Icon className="h-2.5 w-2.5 text-slate-400" />
         <span className="text-[9px] font-bold text-slate-400 uppercase tracking-widest">{label}</span>
      </div>
      <div className="flex items-baseline gap-1">
         <span className="text-sm font-black text-slate-800 font-mono tracking-tighter">{value}</span>
         {unit && <span className="text-[9px] font-bold text-slate-400 uppercase tracking-tighter">{unit}</span>}
      </div>
    </div>
  );
}
