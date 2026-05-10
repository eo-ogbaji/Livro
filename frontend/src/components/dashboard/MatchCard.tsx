"use client";

import Link from "next/link";
import Image from "next/image";
import { TrendingUp, TrendingDown, Minus, AlertTriangle } from "lucide-react";
import { cn, fmtPct, momentumColor, formatMinute } from "@/lib/utils";
import type { MatchSummary } from "@/types";
import { useLiveStore } from "@/store";

interface Props {
  match: MatchSummary;
}

export function MatchCard({ match }: Props) {
  const liveData = useLiveStore((s) => s.liveMatches[match.id]);
  const data = liveData ? {
    ...match,
    home_score: liveData.home_score,
    away_score: liveData.away_score,
    minute: liveData.minute,
    status: liveData.status,
    home_momentum: liveData.momentum.home,
    away_momentum: liveData.momentum.away,
    momentum_delta: liveData.momentum.delta,
    home_goal_5min: liveData.predictions.home_goal_5min,
    away_goal_5min: liveData.predictions.away_goal_5min,
    confidence: liveData.predictions.confidence,
  } : match;

  const delta = data.momentum_delta ?? 0;
  const homeMomentum = data.home_momentum ?? 0.5;
  const awayMomentum = data.away_momentum ?? 0.5;
  const isLive = data.status === "live" || data.status === "halftime";

  const collapseDetected = liveData?.momentum?.tactical_collapse;
  const comebackDetected = liveData?.momentum?.comeback_pattern;
  const highGoalProb = Math.max(data.home_goal_5min ?? 0, data.away_goal_5min ?? 0) > 0.6;

  return (
    <Link href={`/match/${match.id}`}>
      <div className={cn(
        "group relative rounded-lg border p-4 transition-all duration-200 cursor-pointer",
        "bg-livro-surface border-livro-border hover:border-white/20 hover:bg-white/5",
        isLive && "border-l-2 border-l-livro-green",
        collapseDetected && "border-l-2 border-l-livro-red",
      )}>
        {/* Alert badges */}
        <div className="absolute top-2 right-2 flex gap-1">
          {collapseDetected && (
            <span className="px-1.5 py-0.5 text-[10px] font-bold bg-red-500/20 text-red-400 rounded">
              COLLAPSE
            </span>
          )}
          {comebackDetected && (
            <span className="px-1.5 py-0.5 text-[10px] font-bold bg-amber-500/20 text-amber-400 rounded">
              COMEBACK
            </span>
          )}
          {highGoalProb && (
            <span className="px-1.5 py-0.5 text-[10px] font-bold bg-emerald-500/20 text-emerald-400 rounded">
              ⚽ HIGH
            </span>
          )}
        </div>

        {/* League + time */}
        <div className="flex items-center gap-2 mb-3">
          {isLive && <span className="live-dot" />}
          <span className="text-[11px] text-muted-foreground">{data.league_name}</span>
          <span className="ml-auto text-[11px] font-mono text-muted-foreground">
            {formatMinute(data.minute, data.status)}
          </span>
        </div>

        {/* Teams + Score */}
        <div className="flex items-center justify-between mb-3">
          <TeamRow
            name={data.home_team}
            logo={data.home_team_logo}
            momentum={homeMomentum}
            isLeading={delta > 0}
          />
          <div className="text-center px-2">
            <div className="text-2xl font-bold font-mono text-white">
              {data.home_score} — {data.away_score}
            </div>
          </div>
          <TeamRow
            name={data.away_team}
            logo={data.away_team_logo}
            momentum={awayMomentum}
            isLeading={delta < 0}
            reverse
          />
        </div>

        {/* Momentum bar */}
        <div className="mb-3">
          <div className="flex justify-between text-[10px] text-muted-foreground mb-1">
            <span>{fmtPct(homeMomentum)} MOM</span>
            <span>Momentum</span>
            <span>MOM {fmtPct(awayMomentum)}</span>
          </div>
          <div className="h-1.5 rounded-full bg-white/5 overflow-hidden flex">
            <div
              className="h-full rounded-full transition-all duration-500"
              style={{
                width: `${homeMomentum * 100}%`,
                background: `linear-gradient(90deg, ${momentumColor(homeMomentum)}, rgba(255,255,255,0.3))`,
              }}
            />
          </div>
        </div>

        {/* Predictions row */}
        {isLive && data.confidence != null && (
          <div className="grid grid-cols-3 gap-2 text-center">
            <PredCell
              label="Home Goal 5'"
              value={data.home_goal_5min}
              threshold={0.55}
            />
            <PredCell
              label="Confidence"
              value={data.confidence}
              neutral
            />
            <PredCell
              label="Away Goal 5'"
              value={data.away_goal_5min}
              threshold={0.55}
            />
          </div>
        )}
      </div>
    </Link>
  );
}

function TeamRow({
  name, logo, momentum, isLeading, reverse,
}: {
  name: string;
  logo: string | null;
  momentum: number;
  isLeading: boolean;
  reverse?: boolean;
}) {
  return (
    <div className={cn("flex items-center gap-2 min-w-0 flex-1", reverse && "flex-row-reverse")}>
      {logo && (
        <Image
          src={logo}
          alt={name}
          width={24}
          height={24}
          className="rounded-sm object-contain flex-shrink-0"
        />
      )}
      <div className={cn("min-w-0", reverse && "text-right")}>
        <p className="text-sm font-medium text-white truncate">{name}</p>
        <div className={cn("flex items-center gap-1 mt-0.5", reverse && "justify-end")}>
          {isLeading && momentum > 0.6 && (
            <TrendingUp className="h-3 w-3 text-livro-green" />
          )}
          {!isLeading && momentum > 0.6 && (
            <TrendingDown className="h-3 w-3 text-livro-red" />
          )}
          <span className="text-[10px] font-mono" style={{ color: momentumColor(momentum) }}>
            {fmtPct(momentum)}
          </span>
        </div>
      </div>
    </div>
  );
}

function PredCell({
  label, value, threshold, neutral,
}: {
  label: string;
  value: number | null | undefined;
  threshold?: number;
  neutral?: boolean;
}) {
  const pct = value ?? 0;
  const isHigh = !neutral && threshold && pct >= threshold;

  return (
    <div className={cn(
      "rounded px-2 py-1.5 bg-white/5",
      isHigh && "bg-livro-green/10 border border-livro-green/30",
    )}>
      <div className={cn(
        "text-sm font-bold font-mono",
        isHigh ? "text-livro-green" : "text-white",
        !value && "text-muted-foreground",
      )}>
        {fmtPct(value)}
      </div>
      <div className="text-[10px] text-muted-foreground mt-0.5">{label}</div>
    </div>
  );
}
