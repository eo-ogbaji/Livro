"use client";

import { useParams } from "next/navigation";
import { useQuery } from "@tanstack/react-query";
import { matchesApi } from "@/lib/api";
import { Navbar } from "@/components/layout/Navbar";
import { MomentumMeter } from "@/components/match/MomentumMeter";
import { PredictionCards } from "@/components/match/PredictionCards";
import { LiveStatsPanel } from "@/components/match/LiveStatsPanel";
import { AlertFeed } from "@/components/alerts/AlertFeed";
import { MomentumChart } from "@/components/charts/MomentumChart";
import { PressureChart } from "@/components/charts/PressureChart";
import { WinProbChart } from "@/components/charts/WinProbChart";
import { useLiveStore } from "@/store";
import { useMatchWebSocket } from "@/hooks/useWebSocket";
import { useAuthStore } from "@/store";
import { formatMinute, cn } from "@/lib/utils";
import Image from "next/image";
import { ArrowLeft, Brain, Zap } from "lucide-react";
import Link from "next/link";
import { useState } from "react";

type Tab = "momentum" | "predictions" | "stats" | "charts";

export default function MatchPage() {
  const { id } = useParams<{ id: string }>();
  const token = useAuthStore((s) => s.token);
  const [activeTab, setActiveTab] = useState<Tab>("momentum");

  useMatchWebSocket(id, token);

  const { data: match, isLoading } = useQuery({
    queryKey: ["match", id],
    queryFn: () => matchesApi.getDetail(id),
    refetchInterval: 20_000,
  });

  const { data: momentumHistory = [] } = useQuery({
    queryKey: ["momentum-history", id],
    queryFn: () => matchesApi.getMomentumHistory(id),
    refetchInterval: 30_000,
    enabled: !!match,
  });

  const liveData = useLiveStore((s) => s.liveMatches[id]);

  if (isLoading) return <MatchPageSkeleton />;
  if (!match) return <div className="pt-20 text-center text-muted-foreground">Match not found</div>;

  const homeTeam = match.home_team;
  const awayTeam = match.away_team;

  // Merge live WS data over REST data
  const homeMomentum = liveData?.momentum ?? (match.latest_momentum as any) ?? null;
  const predictions = liveData?.predictions ?? match.latest_prediction ?? null;
  const aiText = liveData?.ai_explanation ?? match.ai_explanation ?? null;
  const aiSignals = match.ai_signals ?? [];
  const stats = match.latest_stats;

  const homeScore = liveData?.home_score ?? match.home_score;
  const awayScore = liveData?.away_score ?? match.away_score;
  const minute = liveData?.minute ?? match.minute;
  const status = liveData?.status ?? match.status;

  const isLive = status === "live" || status === "halftime";

  const tabs: { id: Tab; label: string }[] = [
    { id: "momentum", label: "Momentum" },
    { id: "predictions", label: "Predictions" },
    { id: "stats", label: "Live Stats" },
    { id: "charts", label: "Charts" },
  ];

  return (
    <>
      <Navbar />
      <div className="pt-14 min-h-screen bg-livro-darker">
        <div className="max-w-[1400px] mx-auto px-4 py-6">
          {/* Back */}
          <Link href="/dashboard" className="flex items-center gap-1.5 text-sm text-muted-foreground hover:text-white mb-4 w-fit">
            <ArrowLeft className="h-4 w-4" />
            Dashboard
          </Link>

          {/* Match header */}
          <div className="bg-livro-surface border border-livro-border rounded-xl p-6 mb-4">
            <div className="flex items-center justify-between mb-4">
              <div className="text-xs text-muted-foreground">{match.league_name}</div>
              <div className="flex items-center gap-2">
                {isLive && <span className="live-dot" />}
                <span className="text-xs font-mono text-white">{formatMinute(minute, status)}</span>
                <span className={cn(
                  "px-2 py-0.5 rounded text-[10px] font-bold uppercase",
                  isLive ? "bg-livro-green/20 text-livro-green" : "bg-white/10 text-white"
                )}>
                  {status}
                </span>
              </div>
            </div>

            <div className="grid grid-cols-[1fr_auto_1fr] gap-4 items-center">
              <TeamInfo name={homeTeam} logo={match.home_team_logo} align="left" />
              <div className="text-center">
                <div className="text-4xl font-bold font-mono text-white">
                  {homeScore} — {awayScore}
                </div>
                {match.venue && (
                  <p className="text-[11px] text-muted-foreground mt-1">{match.venue}</p>
                )}
              </div>
              <TeamInfo name={awayTeam} logo={match.away_team_logo} align="right" />
            </div>

            {/* AI Summary */}
            {aiText && (
              <div className="mt-4 p-3 bg-white/3 rounded-lg border border-white/8">
                <div className="flex items-center gap-1.5 mb-2">
                  <Brain className="h-3.5 w-3.5 text-livro-blue" />
                  <span className="text-[10px] text-livro-blue font-semibold uppercase tracking-wider">AI Analysis</span>
                </div>
                <p className="text-sm text-gray-300 leading-relaxed">{aiText}</p>
                {aiSignals.length > 0 && (
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {aiSignals.slice(0, 4).map((signal, i) => (
                      <span key={i} className="px-2 py-0.5 bg-white/5 rounded text-[10px] text-muted-foreground">
                        {signal}
                      </span>
                    ))}
                  </div>
                )}
              </div>
            )}
          </div>

          {/* Tabs */}
          <div className="flex gap-1 mb-4 p-1 bg-livro-surface border border-livro-border rounded-lg w-fit">
            {tabs.map(({ id, label }) => (
              <button
                key={id}
                onClick={() => setActiveTab(id)}
                className={cn(
                  "px-4 py-1.5 rounded text-xs font-medium transition-colors",
                  activeTab === id
                    ? "bg-white/10 text-white"
                    : "text-muted-foreground hover:text-white"
                )}
              >
                {label}
              </button>
            ))}
          </div>

          {/* Main content */}
          <div className="grid grid-cols-1 lg:grid-cols-[1fr_300px] gap-4">
            <div>
              {activeTab === "momentum" && homeMomentum && (
                <div className="bg-livro-surface border border-livro-border rounded-xl p-5">
                  <SectionTitle icon={<Zap className="h-4 w-4 text-livro-green" />} title="Live Momentum" />
                  <MomentumMeter momentum={homeMomentum} homeName={homeTeam} awayName={awayTeam} />
                </div>
              )}

              {activeTab === "predictions" && predictions && (
                <div className="bg-livro-surface border border-livro-border rounded-xl p-5">
                  <SectionTitle icon={<Brain className="h-4 w-4 text-livro-blue" />} title="Predictions" />
                  <PredictionCards prediction={predictions} homeName={homeTeam} awayName={awayTeam} />
                </div>
              )}

              {activeTab === "stats" && stats && (
                <div className="bg-livro-surface border border-livro-border rounded-xl p-5">
                  <SectionTitle title="Live Statistics" />
                  <LiveStatsPanel stats={stats} homeName={homeTeam} awayName={awayTeam} />
                </div>
              )}

              {activeTab === "charts" && (
                <div className="space-y-4">
                  <div className="bg-livro-surface border border-livro-border rounded-xl p-5">
                    <SectionTitle title="Momentum History" />
                    <MomentumChart data={momentumHistory} homeName={homeTeam} awayName={awayTeam} height={220} />
                  </div>
                  <div className="bg-livro-surface border border-livro-border rounded-xl p-5">
                    <SectionTitle title="Attack Pressure" />
                    <PressureChart data={momentumHistory} homeName={homeTeam} awayName={awayTeam} height={200} />
                  </div>
                </div>
              )}
            </div>

            {/* Sidebar alerts */}
            <div className="bg-livro-surface border border-livro-border rounded-xl overflow-hidden h-fit sticky top-20">
              <AlertFeed matchId={id} maxHeight="600px" />
            </div>
          </div>
        </div>
      </div>
    </>
  );
}

function TeamInfo({ name, logo, align }: { name: string; logo: string | null; align: "left" | "right" }) {
  return (
    <div className={cn("flex items-center gap-3", align === "right" && "flex-row-reverse")}>
      {logo && (
        <Image src={logo} alt={name} width={48} height={48} className="rounded object-contain" />
      )}
      <h2 className={cn("text-lg font-bold text-white", align === "right" && "text-right")}>{name}</h2>
    </div>
  );
}

function SectionTitle({ title, icon }: { title: string; icon?: React.ReactNode }) {
  return (
    <div className="flex items-center gap-2 mb-4">
      {icon}
      <h3 className="text-sm font-semibold text-white">{title}</h3>
    </div>
  );
}

function MatchPageSkeleton() {
  return (
    <>
      <Navbar />
      <div className="pt-14 min-h-screen bg-livro-darker">
        <div className="max-w-[1400px] mx-auto px-4 py-6">
          <div className="h-48 bg-livro-surface border border-livro-border rounded-xl animate-pulse mb-4" />
          <div className="h-96 bg-livro-surface border border-livro-border rounded-xl animate-pulse" />
        </div>
      </div>
    </>
  );
}
