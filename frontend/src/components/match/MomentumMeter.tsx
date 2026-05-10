"use client";

import { cn, momentumColor, fmtPct } from "@/lib/utils";
import type { MomentumData } from "@/types";

interface Props {
  momentum: MomentumData;
  homeName: string;
  awayName: string;
}

export function MomentumMeter({ momentum, homeName, awayName }: Props) {
  const homeColor = momentumColor(momentum.home);
  const awayColor = momentumColor(momentum.away);

  return (
    <div className="space-y-4">
      {/* Main momentum gauge */}
      <div>
        <div className="flex justify-between text-xs font-mono mb-2">
          <span style={{ color: homeColor }}>{fmtPct(momentum.home)} {homeName}</span>
          <span className="text-muted-foreground">Momentum</span>
          <span style={{ color: awayColor }}>{awayName} {fmtPct(momentum.away)}</span>
        </div>
        <div className="relative h-3 bg-white/5 rounded-full overflow-hidden">
          <div
            className="absolute left-0 top-0 h-full rounded-full transition-all duration-700"
            style={{
              width: `${momentum.home * 100}%`,
              background: `linear-gradient(90deg, ${homeColor}88, ${homeColor})`,
            }}
          />
          {/* Center indicator */}
          <div className="absolute left-1/2 top-0 h-full w-px bg-white/20" />
        </div>
        <div className="flex justify-between text-[10px] text-muted-foreground mt-1">
          <span>Δ {momentum.delta > 0 ? "+" : ""}{(momentum.delta * 100).toFixed(1)}</span>
          <span>Vel {momentum.velocity > 0 ? "+" : ""}{(momentum.velocity * 100).toFixed(1)}/min</span>
        </div>
      </div>

      {/* Sub-scores grid */}
      <div className="grid grid-cols-2 gap-3">
        <SubScore
          label="Attack Intensity"
          homeVal={momentum.home_attack_intensity}
          awayVal={momentum.away_attack_intensity}
          homeName={homeName}
          awayName={awayName}
          homeColor={homeColor}
          awayColor={awayColor}
        />
        <SubScore
          label="Def. Instability"
          homeVal={momentum.home_defensive_instability}
          awayVal={momentum.away_defensive_instability}
          homeName={homeName}
          awayName={awayName}
          homeColor={momentum.home_defensive_instability > 0.6 ? "#FF3B3B" : "#FFB800"}
          awayColor={momentum.away_defensive_instability > 0.6 ? "#FF3B3B" : "#FFB800"}
          invertColors
        />
        <SubScore
          label="Pressure Persistence"
          homeVal={momentum.home_pressure_persistence}
          awayVal={momentum.away_pressure_persistence}
          homeName={homeName}
          awayName={awayName}
          homeColor={homeColor}
          awayColor={awayColor}
        />
      </div>

      {/* Pattern flags */}
      <div className="flex flex-wrap gap-2">
        {momentum.tactical_collapse && (
          <Flag color="#FF3B3B" label="⚠ Tactical Collapse" />
        )}
        {momentum.comeback_pattern && (
          <Flag color="#FFB800" label="↗ Comeback Pattern" />
        )}
        {momentum.is_fake_pressure_home && (
          <Flag color="#6B7280" label={`${homeName}: Fake Pressure`} />
        )}
        {momentum.is_fake_pressure_away && (
          <Flag color="#6B7280" label={`${awayName}: Fake Pressure`} />
        )}
        {momentum.home > 0.7 && (
          <Flag color="#00FF87" label={`${homeName} Dominant`} />
        )}
        {momentum.away > 0.7 && (
          <Flag color="#00FF87" label={`${awayName} Dominant`} />
        )}
      </div>
    </div>
  );
}

function SubScore({
  label, homeVal, awayVal, homeName, awayName, homeColor, awayColor, invertColors,
}: {
  label: string;
  homeVal: number;
  awayVal: number;
  homeName: string;
  awayName: string;
  homeColor: string;
  awayColor: string;
  invertColors?: boolean;
}) {
  return (
    <div className="bg-white/3 rounded-lg p-2.5 border border-white/5">
      <p className="text-[10px] text-muted-foreground mb-2">{label}</p>
      <div className="space-y-1.5">
        <div>
          <div className="flex justify-between text-[10px] mb-0.5">
            <span className="text-white truncate">{homeName}</span>
            <span style={{ color: homeColor }} className="font-mono">{fmtPct(homeVal)}</span>
          </div>
          <div className="h-1 bg-white/5 rounded-full overflow-hidden">
            <div
              className="h-full rounded-full"
              style={{ width: `${homeVal * 100}%`, background: homeColor }}
            />
          </div>
        </div>
        <div>
          <div className="flex justify-between text-[10px] mb-0.5">
            <span className="text-white truncate">{awayName}</span>
            <span style={{ color: awayColor }} className="font-mono">{fmtPct(awayVal)}</span>
          </div>
          <div className="h-1 bg-white/5 rounded-full overflow-hidden">
            <div
              className="h-full rounded-full"
              style={{ width: `${awayVal * 100}%`, background: awayColor }}
            />
          </div>
        </div>
      </div>
    </div>
  );
}

function Flag({ color, label }: { color: string; label: string }) {
  return (
    <span
      className="px-2 py-1 text-[10px] font-semibold rounded border"
      style={{ color, borderColor: `${color}40`, background: `${color}15` }}
    >
      {label}
    </span>
  );
}
