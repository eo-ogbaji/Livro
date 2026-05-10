"use client";

import { useQuery } from "@tanstack/react-query";
import { matchesApi } from "@/lib/api";
import { MatchCard } from "@/components/dashboard/MatchCard";
import { AlertFeed } from "@/components/alerts/AlertFeed";
import { Navbar } from "@/components/layout/Navbar";
import { Activity, RefreshCw } from "lucide-react";
import { useLiveStore } from "@/store";

export default function DashboardPage() {
  const { data: matches = [], isLoading, refetch } = useQuery({
    queryKey: ["live-matches"],
    queryFn: matchesApi.getLive,
    refetchInterval: 15_000,
  });

  const isConnected = useLiveStore((s) => s.isConnected);

  return (
    <>
      <Navbar />
      <div className="pt-14 min-h-screen bg-livro-darker">
        <div className="max-w-[1600px] mx-auto px-4 py-6">
          {/* Header */}
          <div className="flex items-center justify-between mb-6">
            <div>
              <h1 className="text-2xl font-bold text-white flex items-center gap-2">
                <Activity className="h-6 w-6 text-livro-green" />
                Live Intelligence
              </h1>
              <p className="text-sm text-muted-foreground mt-1">
                {matches.length} live match{matches.length !== 1 ? "es" : ""} tracked
                {isConnected && <span className="text-livro-green ml-2">● Real-time</span>}
              </p>
            </div>
            <button
              onClick={() => refetch()}
              className="flex items-center gap-1.5 px-3 py-1.5 text-xs text-muted-foreground hover:text-white border border-livro-border rounded transition-colors"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              Refresh
            </button>
          </div>

          {/* Main grid */}
          <div className="grid grid-cols-1 lg:grid-cols-[1fr_320px] gap-4">
            {/* Matches */}
            <div>
              {isLoading ? (
                <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                  {Array.from({ length: 6 }).map((_, i) => (
                    <MatchCardSkeleton key={i} />
                  ))}
                </div>
              ) : matches.length === 0 ? (
                <div className="flex flex-col items-center justify-center h-64 text-muted-foreground">
                  <Activity className="h-12 w-12 mb-3 opacity-30" />
                  <p className="text-lg">No live matches</p>
                  <p className="text-sm mt-1">Check back when matches are in progress</p>
                </div>
              ) : (
                <div className="grid grid-cols-1 md:grid-cols-2 xl:grid-cols-3 gap-3">
                  {matches
                    .sort((a, b) => {
                      // Sort by momentum activity (most interesting first)
                      const aDelta = Math.abs(a.momentum_delta ?? 0);
                      const bDelta = Math.abs(b.momentum_delta ?? 0);
                      return bDelta - aDelta;
                    })
                    .map((match) => (
                      <MatchCard key={match.id} match={match} />
                    ))}
                </div>
              )}
            </div>

            {/* Alert feed sidebar */}
            <div className="bg-livro-surface border border-livro-border rounded-lg overflow-hidden h-fit sticky top-20">
              <AlertFeed maxHeight="calc(100vh - 120px)" />
            </div>
          </div>
        </div>
      </div>
    </>
  );
}

function MatchCardSkeleton() {
  return (
    <div className="rounded-lg border border-livro-border bg-livro-surface p-4 animate-pulse">
      <div className="h-4 bg-white/10 rounded w-1/3 mb-3" />
      <div className="flex justify-between items-center mb-3">
        <div className="h-5 bg-white/10 rounded w-1/3" />
        <div className="h-8 bg-white/10 rounded w-1/5" />
        <div className="h-5 bg-white/10 rounded w-1/3" />
      </div>
      <div className="h-1.5 bg-white/10 rounded-full mb-3" />
      <div className="grid grid-cols-3 gap-2">
        {[0, 1, 2].map((i) => <div key={i} className="h-12 bg-white/10 rounded" />)}
      </div>
    </div>
  );
}
