"use client";

import {
  ResponsiveContainer,
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
} from "recharts";
import type { MomentumHistoryPoint } from "@/types";

interface Props {
  data: MomentumHistoryPoint[];
  homeName: string;
  awayName: string;
  predictionHistory?: Array<{ minute: number; home_win: number; draw: number; away_win: number }>;
  height?: number;
}

export function WinProbChart({ data, homeName, awayName, predictionHistory, height = 180 }: Props) {
  const chartData = (predictionHistory ?? []).map((p) => ({
    minute: p.minute,
    [homeName]: +(p.home_win * 100).toFixed(1),
    Draw: +(p.draw * 100).toFixed(1),
    [awayName]: +(p.away_win * 100).toFixed(1),
  }));

  if (chartData.length === 0) {
    return (
      <div className="flex items-center justify-center h-32 text-muted-foreground text-sm">
        No probability data yet
      </div>
    );
  }

  return (
    <ResponsiveContainer width="100%" height={height}>
      <LineChart data={chartData} margin={{ top: 8, right: 8, left: -20, bottom: 0 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.05)" />
        <XAxis
          dataKey="minute"
          tick={{ fill: "#6B7280", fontSize: 10 }}
          tickLine={false}
          axisLine={false}
          tickFormatter={(v) => `${v}'`}
        />
        <YAxis
          domain={[0, 100]}
          tick={{ fill: "#6B7280", fontSize: 10 }}
          tickLine={false}
          axisLine={false}
          tickFormatter={(v) => `${v}%`}
        />
        <Tooltip
          formatter={(v: number, name: string) => [`${v.toFixed(1)}%`, name]}
          contentStyle={{ background: "#0A0E1A", border: "1px solid #1F2937", borderRadius: 6 }}
          labelStyle={{ color: "#9CA3AF", fontSize: 11 }}
        />
        <Line type="monotone" dataKey={homeName} stroke="#00FF87" strokeWidth={2} dot={false} />
        <Line type="monotone" dataKey="Draw" stroke="#FFB800" strokeWidth={1.5} dot={false} strokeDasharray="4 4" />
        <Line type="monotone" dataKey={awayName} stroke="#FF3B3B" strokeWidth={2} dot={false} />
        <Legend
          wrapperStyle={{ fontSize: 11, color: "#9CA3AF" }}
          formatter={(v) => <span style={{ color: "#9CA3AF" }}>{v}</span>}
        />
      </LineChart>
    </ResponsiveContainer>
  );
}
