"use client";

import {
  ResponsiveContainer,
  AreaChart,
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ReferenceLine,
  Legend,
} from "recharts";
import type { MomentumHistoryPoint } from "@/types";
import { fmtPct } from "@/lib/utils";

interface Props {
  data: MomentumHistoryPoint[];
  homeName: string;
  awayName: string;
  height?: number;
}

const CustomTooltip = ({ active, payload, label }: any) => {
  if (!active || !payload?.length) return null;
  return (
    <div className="bg-livro-darker border border-livro-border rounded p-2 text-xs">
      <p className="text-muted-foreground mb-1">{label}'</p>
      {payload.map((p: any) => (
        <p key={p.dataKey} style={{ color: p.color }}>
          {p.name}: {fmtPct(p.value)}
        </p>
      ))}
    </div>
  );
};

export function MomentumChart({ data, homeName, awayName, height = 200 }: Props) {
  if (!data.length) {
    return (
      <div className="flex items-center justify-center h-32 text-muted-foreground text-sm">
        No momentum data yet
      </div>
    );
  }

  return (
    <ResponsiveContainer width="100%" height={height}>
      <AreaChart data={data} margin={{ top: 8, right: 8, left: -20, bottom: 0 }}>
        <defs>
          <linearGradient id="homeGrad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="5%" stopColor="#00FF87" stopOpacity={0.3} />
            <stop offset="95%" stopColor="#00FF87" stopOpacity={0} />
          </linearGradient>
          <linearGradient id="awayGrad" x1="0" y1="0" x2="0" y2="1">
            <stop offset="5%" stopColor="#FF3B3B" stopOpacity={0.3} />
            <stop offset="95%" stopColor="#FF3B3B" stopOpacity={0} />
          </linearGradient>
        </defs>
        <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.05)" />
        <XAxis
          dataKey="minute"
          tick={{ fill: "#6B7280", fontSize: 10 }}
          tickLine={false}
          axisLine={false}
          tickFormatter={(v) => `${v}'`}
        />
        <YAxis
          domain={[0, 1]}
          tick={{ fill: "#6B7280", fontSize: 10 }}
          tickLine={false}
          axisLine={false}
          tickFormatter={(v) => `${(v * 100).toFixed(0)}%`}
        />
        <Tooltip content={<CustomTooltip />} />
        <ReferenceLine y={0.5} stroke="rgba(255,255,255,0.15)" strokeDasharray="4 4" />
        <Area
          type="monotone"
          dataKey="home_momentum"
          name={homeName}
          stroke="#00FF87"
          strokeWidth={2}
          fill="url(#homeGrad)"
          dot={false}
        />
        <Area
          type="monotone"
          dataKey="away_momentum"
          name={awayName}
          stroke="#FF3B3B"
          strokeWidth={2}
          fill="url(#awayGrad)"
          dot={false}
        />
        <Legend
          wrapperStyle={{ fontSize: 11, color: "#9CA3AF" }}
          formatter={(value) => <span style={{ color: "#9CA3AF" }}>{value}</span>}
        />
      </AreaChart>
    </ResponsiveContainer>
  );
}
