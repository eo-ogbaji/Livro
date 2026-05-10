"use client";

import type { LiveStats } from "@/types";

interface Props {
  stats: LiveStats;
  homeName: string;
  awayName: string;
}

export function LiveStatsPanel({ stats, homeName, awayName }: Props) {
  const rows: Array<{ label: string; home: number | string | null; away: number | string | null; highlight?: boolean }> = [
    { label: "Possession", home: stats.home_possession != null ? `${stats.home_possession.toFixed(0)}%` : null, away: stats.away_possession != null ? `${stats.away_possession.toFixed(0)}%` : null },
    { label: "Shots", home: stats.home_shots, away: stats.away_shots },
    { label: "Shots on Target", home: stats.home_shots_on_target, away: stats.away_shots_on_target, highlight: true },
    { label: "Dangerous Attacks", home: stats.home_dangerous_attacks, away: stats.away_dangerous_attacks, highlight: true },
    { label: "Total Attacks", home: stats.home_attacks, away: stats.away_attacks },
    { label: "Corners", home: stats.home_corners, away: stats.away_corners },
    { label: "Yellow Cards", home: stats.home_yellow_cards, away: stats.away_yellow_cards },
    { label: "Red Cards", home: stats.home_red_cards, away: stats.away_red_cards },
    { label: "xG", home: stats.home_xg?.toFixed(2) ?? null, away: stats.away_xg?.toFixed(2) ?? null, highlight: true },
  ];

  return (
    <div className="space-y-1">
      {/* Header */}
      <div className="grid grid-cols-3 gap-2 px-2 py-1.5 text-[11px] font-medium text-muted-foreground border-b border-livro-border">
        <span className="text-left">{homeName}</span>
        <span className="text-center">Stat</span>
        <span className="text-right">{awayName}</span>
      </div>

      {rows.map(({ label, home, away, highlight }) => {
        const homeNum = typeof home === "number" ? home : parseFloat(String(home ?? "0"));
        const awayNum = typeof away === "number" ? away : parseFloat(String(away ?? "0"));
        const homeLeads = homeNum > awayNum;
        const awayLeads = awayNum > homeNum;

        return (
          <StatRow
            key={label}
            label={label}
            homeValue={home}
            awayValue={away}
            homeLeads={homeLeads}
            awayLeads={awayLeads}
            highlight={highlight}
          />
        );
      })}
    </div>
  );
}

function StatRow({
  label, homeValue, awayValue, homeLeads, awayLeads, highlight,
}: {
  label: string;
  homeValue: number | string | null;
  awayValue: number | string | null;
  homeLeads: boolean;
  awayLeads: boolean;
  highlight?: boolean;
}) {
  const display = (v: number | string | null) => v ?? "—";

  return (
    <div className="grid grid-cols-3 gap-2 px-2 py-1.5 text-sm rounded transition-colors hover:bg-white/3">
      <span className={homeLeads && highlight ? "text-livro-green font-bold font-mono" : "font-mono text-white"}>
        {display(homeValue)}
      </span>
      <span className="text-center text-[11px] text-muted-foreground">{label}</span>
      <span className={`text-right ${awayLeads && highlight ? "text-livro-red font-bold font-mono" : "font-mono text-white"}`}>
        {display(awayValue)}
      </span>
    </div>
  );
}
