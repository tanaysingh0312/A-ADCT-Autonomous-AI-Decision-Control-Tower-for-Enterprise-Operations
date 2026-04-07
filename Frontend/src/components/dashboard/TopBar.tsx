import { useState } from "react";
import { Switch } from "@/components/ui/switch";
import { Clock, Radio, Activity, Globe, Shield } from "lucide-react";
import { cn } from "@/lib/utils";

interface TopBarProps {
  systemOnline: boolean;
}

export function TopBar({ systemOnline }: TopBarProps) {
  const [autonomous, setAutonomous] = useState(false);
  const [timeFilter, setTimeFilter] = useState("24h");

  return (
    <div className="flex items-center justify-between w-full h-full py-2">
      <div className="flex items-center gap-6">
        {/* Connection Status */}
        <div className="flex items-center gap-2.5 px-3 py-1.5 bg-slate-50 border border-slate-100 rounded-full shadow-inner">
           <div className={cn(
             "h-2 w-2 rounded-full",
             systemOnline ? "bg-emerald-500 shadow-[0_0_8px_rgba(16,185,129,0.5)] animate-pulse" : "bg-red-500 shadow-[0_0_8px_rgba(239,68,68,0.5)]"
           )} />
           <span className="text-[10px] font-black text-slate-500 uppercase tracking-widest leading-none">
             {systemOnline ? "System Online" : "Service Degraded"}
           </span>
        </div>

        {/* Region / Node Info */}
        <div className="hidden lg:flex items-center gap-4 text-slate-400">
           <div className="flex items-center gap-1.5 border-r border-slate-200 pr-4">
              <Globe className="h-3 w-3" />
              <span className="text-[10px] font-bold uppercase tracking-tighter">us-east-1a</span>
           </div>
           <div className="flex items-center gap-1.5 border-r border-slate-200 pr-4">
              <Activity className="h-3 w-3" />
              <span className="text-[10px] font-bold uppercase tracking-tighter">cluster-x10</span>
           </div>
           <div className="flex items-center gap-1.5">
              <Shield className="h-3 w-3" />
              <span className="text-[10px] font-bold uppercase tracking-tighter">hardened</span>
           </div>
        </div>
      </div>

      <div className="flex items-center gap-6">
        {/* Time filter */}
        <div className="flex items-center gap-2.5 p-1 bg-slate-100/50 border border-slate-100 rounded-xl">
          {["1h", "6h", "24h", "7d"].map((t) => (
            <button
              key={t}
              onClick={() => setTimeFilter(t)}
              className={cn(
                "px-3 py-1 text-[10px] font-black rounded-lg transition-all uppercase tracking-widest font-mono",
                timeFilter === t
                  ? "bg-white text-blue-600 shadow-sm border border-slate-200"
                  : "hover:text-slate-600 text-slate-400"
              )}
            >
              {t}
            </button>
          ))}
        </div>

        {/* Autonomous toggle */}
        <div className="flex items-center gap-3 pl-6 border-l border-slate-200">
          <div className="flex flex-col items-end">
            <span className={cn(
              "text-[9px] font-black uppercase tracking-[0.15em] transition-colors",
              autonomous ? "text-blue-600" : "text-slate-400"
            )}>
              Autonomous
            </span>
            <span className="text-[7px] font-bold text-slate-300 uppercase tracking-widest">Decision Loop</span>
          </div>
          <Switch
            checked={autonomous}
            onCheckedChange={setAutonomous}
            className="data-[state=checked]:bg-blue-600 scale-90"
          />
        </div>
      </div>
    </div>
  );
}
