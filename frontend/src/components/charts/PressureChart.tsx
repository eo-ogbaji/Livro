"use client";

import {
  ResponsiveContainer,
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ReferenceLine,
} from "recharts";
import type { MomentumHistoryPoint } from "@/types";

interface Props {
  data: MomentumHistoryPoint[];
  homeName: string;
  awayName: string;
  height?: number;
}

export function PressureChart({ data, homeName, awayName, height = 180 }: Props) {
  const chartData = data.map((d) => ({
    minute: d.minute,
    [homeName]: +(d.home_attack_intensity * 100).toFixed(1),
    [awayName]: -(d.away_attack_intensity * 100).toFixed(1),  // negative = away side
    homeInstability: +(d.home_defensive_instability * 100).toFixed(1),
    awayInstability: -(d.away_defensive_instability * 100).toFixed(1),
  }));

  return (
    <ResponsiveContainer width="100%" height={height}>
      <BarChart data={chartData} margin={{ top: 8, right: 8, left: -20, bottom: 0 }}>
        <CartesianGrid strokeDasharray="3 3" stroke="rgba(255,255,255,0.05)" />
        <XAxis
          dataKey="minute"
          tick={{ fill: "#6B7280", fontSize: 10 }}
          tickLine={false}
          axisLine={false}
          tickFormatter={(v) => `${v}'`}
        />
        <YAxis
          tick={{ fill: "#6B7280", fontSize: 10 }}
          tickLine={false}
          axisLine={false}
          tickFormatter={(v) => `${Math.abs(v)}%`}
        />
        <Tooltip
          formatter={(v: number, name: string) => [`${Math.abs(v).toFixed(1)}%`, name]}
          contentStyle={{ background: "#0A0E1A", border: "1px solid #1F2937", borderRadius: 6 }}
          labelStyle={{ color: "#9CA3AF", fontSize: 11 }}
        />
        <ReferenceLine y={0} stroke="rgba(255,255,255,0.2)" />
        <Bar dataKey={homeName} fill="#00FF87" opacity={0.8} radius={[2, 2, 0, 0]} />
        <Bar dataKey={awayName} fill="#FF3B3B" opacity={0.8} radius={[0, 0, 2, 2]} />
        <Legend
          wrapperStyle={{ fontSize: 11, color: "#9CA3AF" }}
          formatter={(value) => <span style={{ color: "#9CA3AF" }}>{value}</span>}
        />
      </BarChart>
    </ResponsiveContainer>
  );
}
