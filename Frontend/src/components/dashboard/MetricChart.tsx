import {
  ResponsiveContainer,
  AreaChart,
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ReferenceLine,
} from "recharts";

interface MetricChartProps {
  data: any[];
  dataKey: string;
  title: string;
  color?: string;
  unit?: string;
  height?: number;
  threshold?: number;
}

const CustomTooltip = ({ active, payload, label, unit }: any) => {
  if (!active || !payload?.length) return null;
  return (
    <div className="bg-white/95 backdrop-blur-md border border-slate-200 p-3 shadow-xl rounded-xl text-xs">
      <p className="text-slate-400 font-bold uppercase tracking-wider mb-2 text-[9px]">{label}</p>
      {payload.map((p: any, i: number) => (
        <div key={i} className="flex items-center justify-between gap-4">
          <span className="text-slate-600 font-medium">{p.name || 'Value'}:</span>
          <span className="font-mono font-bold text-slate-900">
            {p.value?.toFixed?.(2) ?? p.value}{unit}
          </span>
        </div>
      ))}
    </div>
  );
};

export function MetricChart({
  data,
  dataKey,
  title,
  color = "hsl(221, 90%, 56%)",
  unit = "",
  height = 280,
  threshold,
}: MetricChartProps) {
  return (
    <div className="platform-card p-6 group">
      <div className="flex items-center justify-between mb-6">
        <div className="space-y-1">
          <h3 className="text-[10px] font-black uppercase tracking-[0.2em] text-slate-400">
            {title}
          </h3>
          <div className="flex items-center gap-2">
            <span className="text-2xl font-black text-slate-900 tracking-tight">
              {data.length > 0 ? (data[data.length - 1][dataKey]?.toFixed(1) ?? '0') : '0'}
              <span className="text-sm font-bold text-slate-400 ml-1">{unit}</span>
            </span>
          </div>
        </div>
        <div className="flex items-center gap-1">
            <div className="w-2 h-2 rounded-full bg-emerald-500 animate-pulse" />
            <span className="text-[9px] font-bold text-emerald-600 uppercase tracking-widest">Live</span>
        </div>
      </div>
      
      <ResponsiveContainer width="100%" height={height}>
        <AreaChart data={data} margin={{ top: 10, right: 10, left: -20, bottom: 0 }}>
          <defs>
            <linearGradient id={`grad-${dataKey}`} x1="0" y1="0" x2="0" y2="1">
              <stop offset="5%" stopColor={color} stopOpacity={0.15} />
              <stop offset="95%" stopColor={color} stopOpacity={0.01} />
            </linearGradient>
          </defs>
          <CartesianGrid
            strokeDasharray="4 4"
            stroke="hsl(214, 32%, 91%)"
            vertical={false}
          />
          <XAxis
            dataKey="time"
            tick={{ fill: "hsl(215, 16%, 47%)", fontSize: 9, fontWeight: 600 }}
            axisLine={{ stroke: "hsl(214, 32%, 91%)" }}
            tickLine={false}
            dy={10}
          />
          <YAxis
            tick={{ fill: "hsl(215, 16%, 47%)", fontSize: 9, fontWeight: 600, fontFamily: "JetBrains Mono" }}
            axisLine={false}
            tickLine={false}
            dx={-10}
          />
          <Tooltip 
            content={<CustomTooltip unit={unit} />} 
            cursor={{ stroke: color, strokeWidth: 1, strokeDasharray: '4 4' }}
          />
          {threshold && (
            <ReferenceLine 
              y={threshold} 
              stroke="hsl(0, 84%, 60%)" 
              strokeDasharray="3 3" 
              label={{ position: 'right', value: 'LIMIT', fill: 'hsl(0, 84%, 60%)', fontSize: 8, fontWeight: 900 }} 
            />
          )}
          <Area
            type="monotone"
            dataKey={dataKey}
            stroke={color}
            strokeWidth={3}
            fill={`url(#grad-${dataKey})`}
            dot={false}
            activeDot={{ r: 5, stroke: '#fff', strokeWidth: 2, fill: color, shadow: '0 0 10px rgba(0,0,0,0.1)' }}
            animationDuration={1500}
          />
        </AreaChart>
      </ResponsiveContainer>
      
      <div className="mt-4 pt-4 border-t border-slate-100 flex items-center justify-between">
         <span className="text-[9px] font-bold text-slate-400 uppercase tracking-widest">Cluster Distribution</span>
         <div className="flex gap-4">
            <div className="flex items-center gap-1.5">
               <div className="w-1.5 h-1.5 rounded-full bg-blue-500" />
               <span className="text-[9px] font-bold text-slate-600 uppercase tracking-tighter">Avg</span>
            </div>
            <div className="flex items-center gap-1.5">
               <div className="w-1.5 h-1.5 rounded-full bg-slate-200" />
               <span className="text-[9px] font-bold text-slate-600 uppercase tracking-tighter">95th</span>
            </div>
         </div>
      </div>
    </div>
  );
}
