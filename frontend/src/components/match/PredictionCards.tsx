"use client";

import { cn, fmtPct, fmtOdds } from "@/lib/utils";
import type { PredictionData } from "@/types";
import { TrendingUp, Target, Repeat2, AlertCircle, Minus } from "lucide-react";

interface Props {
  prediction: PredictionData;
  homeName: string;
  awayName: string;
}

export function PredictionCards({ prediction, homeName, awayName }: Props) {
  return (
    <div className="space-y-3">
      {/* Confidence bar */}
      <div className="flex items-center gap-3 p-3 bg-white/3 rounded-lg border border-white/5">
        <div className="flex-1">
          <div className="flex justify-between text-xs mb-1">
            <span className="text-muted-foreground">Model Confidence</span>
            <span className="text-white font-mono font-bold">{fmtPct(prediction.confidence)}</span>
          </div>
          <div className="h-1.5 bg-white/10 rounded-full overflow-hidden">
            <div
              className="h-full rounded-full transition-all"
              style={{
                width: `${prediction.confidence * 100}%`,
                background: prediction.confidence > 0.7 ? "#00FF87" : prediction.confidence > 0.5 ? "#FFB800" : "#6B7280",
              }}
            />
          </div>
        </div>
        <span className="text-[10px] text-muted-foreground">v{prediction.generated_at ? "2.0" : "—"}</span>
      </div>

      {/* Goal predictions */}
      <div className="grid grid-cols-2 gap-2">
        <GoalCard
          label={`${homeName} Goal`}
          prob5={prediction.home_goal_5min}
          prob15={prediction.home_goal_15min}
          color="#00FF87"
        />
        <GoalCard
          label={`${awayName} Goal`}
          prob5={prediction.away_goal_5min}
          prob15={prediction.away_goal_15min}
          color="#FF3B3B"
        />
      </div>

      {/* Match outcome */}
      <div>
        <p className="text-[10px] text-muted-foreground mb-2 uppercase tracking-wider">Match Outcome</p>
        <div className="grid grid-cols-3 gap-2">
          <OutcomeCard label={homeName} prob={prediction.home_win} color="#00FF87" />
          <OutcomeCard label="Draw" prob={prediction.draw} color="#FFB800" />
          <OutcomeCard label={awayName} prob={prediction.away_win} color="#FF3B3B" />
        </div>
      </div>

      {/* Over/Under + BTTS */}
      <div>
        <p className="text-[10px] text-muted-foreground mb-2 uppercase tracking-wider">Markets</p>
        <div className="grid grid-cols-2 gap-2">
          <MarketCard
            label="Over 2.5"
            prob={prediction.over_25}
            icon={<TrendingUp className="h-3.5 w-3.5" />}
            high={prediction.over_25 > 0.65}
          />
          <MarketCard
            label="Over 3.5"
            prob={prediction.over_35}
            icon={<TrendingUp className="h-3.5 w-3.5" />}
            high={prediction.over_35 > 0.55}
          />
          <MarketCard
            label="BTTS"
            prob={prediction.btts}
            icon={<Repeat2 className="h-3.5 w-3.5" />}
            high={prediction.btts > 0.65}
          />
          <MarketCard
            label="No More Goals"
            prob={prediction.no_more_goals}
            icon={<Minus className="h-3.5 w-3.5" />}
            high={false}
          />
        </div>
      </div>

      {/* Comeback probs */}
      {(prediction.home_comeback > 0.15 || prediction.away_comeback > 0.15) && (
        <div>
          <p className="text-[10px] text-muted-foreground mb-2 uppercase tracking-wider">Comeback</p>
          <div className="grid grid-cols-2 gap-2">
            {prediction.home_comeback > 0.1 && (
              <MarketCard
                label={`${homeName} Comeback`}
                prob={prediction.home_comeback}
                icon={<AlertCircle className="h-3.5 w-3.5" />}
                high={prediction.home_comeback > 0.3}
              />
            )}
            {prediction.away_comeback > 0.1 && (
              <MarketCard
                label={`${awayName} Comeback`}
                prob={prediction.away_comeback}
                icon={<AlertCircle className="h-3.5 w-3.5" />}
                high={prediction.away_comeback > 0.3}
              />
            )}
          </div>
        </div>
      )}
    </div>
  );
}

function GoalCard({ label, prob5, prob15, color }: {
  label: string; prob5: number; prob15: number; color: string;
}) {
  const isHigh = prob5 > 0.55;
  return (
    <div className={cn(
      "rounded-lg p-3 border transition-all",
      isHigh
        ? "border-opacity-50 bg-opacity-10"
        : "border-white/5 bg-white/3",
    )}
      style={isHigh ? { borderColor: `${color}50`, background: `${color}08` } : {}}
    >
      <Target className="h-4 w-4 mb-2" style={{ color }} />
      <p className="text-[10px] text-muted-foreground mb-1">{label}</p>
      <div className="flex items-baseline gap-2">
        <span className="text-xl font-bold font-mono" style={{ color: isHigh ? color : "#fff" }}>
          {fmtPct(prob5)}
        </span>
        <span className="text-[10px] text-muted-foreground">5min</span>
      </div>
      <p className="text-[10px] text-muted-foreground mt-1">{fmtPct(prob15)} in 15min</p>
    </div>
  );
}

function OutcomeCard({ label, prob, color }: { label: string; prob: number; color: string }) {
  return (
    <div className="bg-white/3 rounded-lg p-2.5 border border-white/5 text-center">
      <div className="text-lg font-bold font-mono" style={{ color }}>{fmtPct(prob)}</div>
      <div className="text-[10px] text-muted-foreground mt-0.5 truncate">{label}</div>
      <div className="text-[10px] text-muted-foreground/60 font-mono">{fmtOdds(prob)}</div>
    </div>
  );
}

function MarketCard({ label, prob, icon, high }: {
  label: string; prob: number; icon: React.ReactNode; high: boolean;
}) {
  return (
    <div className={cn(
      "flex items-center gap-2 p-2.5 rounded-lg border",
      high ? "border-livro-green/30 bg-livro-green/5" : "border-white/5 bg-white/3",
    )}>
      <span className={cn("flex-shrink-0", high ? "text-livro-green" : "text-muted-foreground")}>
        {icon}
      </span>
      <div className="min-w-0">
        <div className={cn("text-sm font-bold font-mono", high ? "text-livro-green" : "text-white")}>
          {fmtPct(prob)}
        </div>
        <div className="text-[10px] text-muted-foreground truncate">{label}</div>
      </div>
      <span className="ml-auto text-[10px] font-mono text-muted-foreground/60">{fmtOdds(prob)}</span>
    </div>
  );
}
