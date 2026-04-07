import { cn } from "@/lib/utils";
import { LucideIcon, TrendingUp, TrendingDown, Minus, Activity } from "lucide-react";
import { AreaChart, Area, ResponsiveContainer, YAxis } from "recharts";

interface KPICardProps {
  title: string;
  value: string | number;
  change?: number;
  icon: LucideIcon;
  sparklineData?: number[];
  color: "primary" | "success" | "destructive" | "warning" | "info";
  unit?: string;
  subtitle?: string;
}

const colorMap = {
  primary: { text: "text-blue-600", fill: "hsl(221, 90%, 56%)", bg: "bg-blue-50", border: "border-blue-100" },
  success: { text: "text-emerald-600", fill: "hsl(142, 71%, 45%)", bg: "bg-emerald-50", border: "border-emerald-100" },
  destructive: { text: "text-red-600", fill: "hsl(0, 84%, 60%)", bg: "bg-red-50", border: "border-red-100" },
  warning: { text: "text-amber-600", fill: "hsl(38, 92%, 50%)", bg: "bg-amber-50", border: "border-amber-100" },
  info: { text: "text-cyan-600", fill: "hsl(199, 89%, 48%)", bg: "bg-cyan-50", border: "border-cyan-100" },
};

export function KPICard({ 
  title, 
  value, 
  change, 
  icon: Icon, 
  sparklineData, 
  color, 
  unit,
  subtitle = "Real-time stream" 
}: KPICardProps) {
  const c = colorMap[color];
  const chartData = (sparklineData ?? []).map((v, i) => ({ v, i }));

  const TrendIcon = change == null ? Minus : change >= 0 ? TrendingUp : TrendingDown;
  const isPositiveTrend = change != null && change >= 0;
  
  // Logic for whether specific color trend is "good" or "bad"
  const isGoodTrend = color === "destructive" ? !isPositiveTrend : isPositiveTrend;
  const trendColorClass = change == null 
    ? "text-slate-400" 
    : isGoodTrend ? "text-emerald-600 bg-emerald-50" : "text-red-600 bg-red-50";

  return (
    <div className="platform-card p-0 group relative overflow-hidden flex flex-col h-full">
      <div className="p-5 flex-1 space-y-4">
        <div className="flex items-center justify-between">
          <div className="space-y-1">
            <span className="text-[10px] font-black uppercase tracking-[0.2em] text-slate-400">
              {title}
            </span>
            <p className="text-[9px] font-bold text-slate-300 uppercase tracking-widest">{subtitle}</p>
          </div>
          <div className={cn("p-2.5 rounded-xl border transition-colors duration-300", c.bg, c.border, c.text)}>
            <Icon className="h-4 w-4" />
          </div>
        </div>

        <div className="space-y-1">
          <div className="flex items-baseline gap-1.5">
            <span className="font-display text-3xl font-black text-slate-900 tracking-tighter metric-num">
              {value}
            </span>
            {unit && <span className="text-sm font-bold text-slate-400 uppercase tracking-tighter">{unit}</span>}
          </div>
          
          <div className="flex items-center gap-2">
            {change != null && (
              <div className={cn("flex items-center gap-1 px-1.5 py-0.5 rounded-full text-[10px] font-bold transition-all duration-300", trendColorClass)}>
                <TrendIcon className="h-2.5 w-2.5" />
                <span>{Math.abs(change).toFixed(1)}%</span>
              </div>
            )}
            <span className="text-[9px] font-bold text-slate-400 uppercase tracking-widest">vs last hour</span>
          </div>
        </div>
      </div>

      {chartData.length > 2 && (
        <div className="h-16 w-full mt-auto opacity-80 group-hover:opacity-100 transition-opacity border-t border-slate-50">
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={chartData} margin={{ top: 0, right: 0, left: 0, bottom: 0 }}>
              <defs>
                <linearGradient id={`kpi-${title}`} x1="0" y1="0" x2="0" y2="1">
                  <stop offset="0%" stopColor={c.fill} stopOpacity={0.1} />
                  <stop offset="100%" stopColor={c.fill} stopOpacity={0.02} />
                </linearGradient>
              </defs>
              <Area
                type="monotone"
                dataKey="v"
                stroke={c.fill}
                strokeWidth={2}
                fill={`url(#kpi-${title})`}
                dot={false}
                isAnimationActive={true}
                animationDuration={2000}
              />
            </AreaChart>
          </ResponsiveContainer>
        </div>
      )}

      {/* Subtle bottom accent line */}
      <div className={cn("h-1 w-full", c.bg)} style={{ background: `linear-gradient(90deg, transparent, ${c.fill}, transparent)` }} />
    </div>
  );
}
