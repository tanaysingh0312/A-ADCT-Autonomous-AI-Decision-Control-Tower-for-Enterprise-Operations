import { 
  ResponsiveContainer, 
  RadarChart as RechartsRadar, 
  PolarGrid, 
  PolarAngleAxis, 
  Radar, 
  Tooltip,
  PolarRadiusAxis
} from "recharts";

interface RadarChartProps {
  data: { axis: string; value: number }[];
}

const CustomTooltip = ({ active, payload }: any) => {
  if (!active || !payload?.length) return null;
  const data = payload[0].payload;
  return (
    <div className="bg-white/95 backdrop-blur-md border border-slate-200 p-3 shadow-xl rounded-xl text-xs">
      <p className="text-slate-400 font-bold uppercase tracking-wider mb-2 text-[9px]">{data.axis}</p>
      <div className="flex items-center gap-2">
        <div className="w-2 h-2 rounded-full bg-blue-500" />
        <span className="font-mono font-bold text-slate-900">
          {(data.value * 100).toFixed(1)}%
        </span>
      </div>
    </div>
  );
};

export function DecisionRadarChart({ data }: RadarChartProps) {
  return (
    <div className="w-full h-[320px] relative">
      <div className="absolute inset-0 flex items-center justify-center opacity-[0.03] pointer-events-none">
        <div className="w-48 h-48 border-[12px] border-blue-500 rounded-full" />
      </div>
      <ResponsiveContainer width="100%" height="100%">
        <RechartsRadar data={data} cx="50%" cy="50%" outerRadius="80%">
          <PolarGrid stroke="hsl(214, 32%, 91%)" strokeWidth={1.5} />
          <PolarAngleAxis 
            dataKey="axis" 
            tick={{ fill: "hsl(215, 16%, 47%)", fontSize: 10, fontWeight: 700, textTransform: 'uppercase' }}
          />
          <PolarRadiusAxis 
            angle={90} 
            domain={[0, 1]} 
            tick={false} 
            axisLine={false} 
          />
          <Radar
            name="Ensemble Consensus"
            dataKey="value"
            stroke="hsl(221, 90%, 56%)"
            fill="hsl(221, 90%, 56%)"
            fillOpacity={0.15}
            strokeWidth={3}
            dot={{ r: 4, fill: "hsl(221, 90%, 56%)", stroke: "#fff", strokeWidth: 2 }}
            activeDot={{ r: 6, fill: "hsl(221, 90%, 56%)", stroke: "#fff", strokeWidth: 2 }}
            animationDuration={1500}
          />
          <Tooltip content={<CustomTooltip />} />
        </RechartsRadar>
      </ResponsiveContainer>
    </div>
  );
}
