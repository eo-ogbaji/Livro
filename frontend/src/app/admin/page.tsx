"use client";

import { useQuery, useMutation } from "@tanstack/react-query";
import { adminApi } from "@/lib/api";
import { Navbar } from "@/components/layout/Navbar";
import { Settings, Database, Wifi, Activity, Trash2, RefreshCw, BarChart3 } from "lucide-react";
import { cn } from "@/lib/utils";
import { toast } from "sonner";

export default function AdminPage() {
  const { data: health, refetch: refetchHealth } = useQuery({
    queryKey: ["admin-health"],
    queryFn: adminApi.health,
    refetchInterval: 10_000,
  });

  const { data: stats, refetch: refetchStats } = useQuery({
    queryKey: ["admin-stats"],
    queryFn: adminApi.stats,
    refetchInterval: 30_000,
  });

  const { data: ingestion } = useQuery({
    queryKey: ["admin-ingestion"],
    queryFn: adminApi.ingestionStatus,
    refetchInterval: 15_000,
  });

  const flushMutation = useMutation({
    mutationFn: adminApi.flushCache,
    onSuccess: () => toast.success("Cache flushed"),
    onError: () => toast.error("Failed to flush cache"),
  });

  const statusColor = (s: string | undefined) =>
    s === "ok" ? "#00FF87" : s === "degraded" ? "#FFB800" : "#FF3B3B";

  return (
    <>
      <Navbar />
      <div className="pt-14 min-h-screen bg-livro-darker">
        <div className="max-w-[1200px] mx-auto px-4 py-6">
          <div className="flex items-center justify-between mb-6">
            <h1 className="text-2xl font-bold text-white flex items-center gap-2">
              <Settings className="h-6 w-6 text-livro-green" />
              System Administration
            </h1>
            <button
              onClick={() => { refetchHealth(); refetchStats(); }}
              className="flex items-center gap-1.5 px-3 py-1.5 text-xs text-muted-foreground hover:text-white border border-livro-border rounded"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              Refresh
            </button>
          </div>

          {/* Health status */}
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mb-6">
            <HealthCard
              label="System"
              status={health?.status}
              icon={<Activity className="h-5 w-5" />}
            />
            <HealthCard
              label="Database"
              status={health?.database}
              icon={<Database className="h-5 w-5" />}
            />
            <HealthCard
              label="Redis"
              status={health?.redis}
              icon={<Activity className="h-5 w-5" />}
            />
            <HealthCard
              label="WebSockets"
              status="ok"
              value={health?.ws_connections}
              icon={<Wifi className="h-5 w-5" />}
            />
          </div>

          {/* Stats grid */}
          {stats && (
            <div className="grid grid-cols-2 md:grid-cols-3 lg:grid-cols-6 gap-3 mb-6">
              <StatCard label="Live Matches" value={stats.live_matches} color="#00FF87" />
              <StatCard label="Total Matches" value={stats.total_matches} />
              <StatCard label="Predictions" value={stats.total_predictions} />
              <StatCard label="Alerts" value={stats.total_alerts} color="#FFB800" />
              <StatCard label="Snapshots" value={stats.total_snapshots} />
              <StatCard label="Redis MB" value={stats.redis_memory_used_mb} suffix="MB" />
            </div>
          )}

          {/* Ingestion status */}
          {ingestion && (
            <div className="bg-livro-surface border border-livro-border rounded-xl p-5 mb-4">
              <h3 className="text-sm font-semibold text-white mb-3 flex items-center gap-2">
                <BarChart3 className="h-4 w-4 text-livro-blue" />
                Ingestion Status
              </h3>
              <div className="grid grid-cols-3 gap-4">
                <div>
                  <p className="text-2xl font-bold font-mono text-white">{ingestion.snapshots_last_5min}</p>
                  <p className="text-xs text-muted-foreground mt-1">Snapshots / 5min</p>
                </div>
                <div>
                  <p className="text-2xl font-bold font-mono text-white">{ingestion.predictions_last_5min}</p>
                  <p className="text-xs text-muted-foreground mt-1">Predictions / 5min</p>
                </div>
                <div>
                  <div className={cn(
                    "inline-flex items-center gap-1.5 px-2 py-1 rounded text-sm font-semibold",
                    ingestion.ingestion_active
                      ? "bg-livro-green/10 text-livro-green"
                      : "bg-livro-red/10 text-livro-red"
                  )}>
                    <span className={cn("h-2 w-2 rounded-full", ingestion.ingestion_active ? "live-dot" : "bg-livro-red")} />
                    {ingestion.ingestion_active ? "Active" : "Inactive"}
                  </div>
                  <p className="text-xs text-muted-foreground mt-1">Worker Status</p>
                </div>
              </div>
            </div>
          )}

          {/* Actions */}
          <div className="bg-livro-surface border border-livro-border rounded-xl p-5">
            <h3 className="text-sm font-semibold text-white mb-3">Actions</h3>
            <div className="flex gap-3">
              <button
                onClick={() => flushMutation.mutate()}
                disabled={flushMutation.isPending}
                className="flex items-center gap-1.5 px-4 py-2 text-sm text-livro-red border border-livro-red/30 rounded hover:bg-livro-red/10 transition-colors disabled:opacity-50"
              >
                <Trash2 className="h-4 w-4" />
                Flush Cache
              </button>
            </div>
          </div>
        </div>
      </div>
    </>
  );
}

function HealthCard({ label, status, icon, value }: {
  label: string; status?: string; icon: React.ReactNode; value?: number;
}) {
  const color = status === "ok" ? "#00FF87" : status === "degraded" ? "#FFB800" : "#FF3B3B";
  return (
    <div className="bg-livro-surface border border-livro-border rounded-lg p-4">
      <div className="flex items-center justify-between mb-2">
        <span style={{ color }} className="opacity-80">{icon}</span>
        <div className="h-2 w-2 rounded-full" style={{ background: color }} />
      </div>
      <p className="text-lg font-bold" style={{ color }}>
        {value !== undefined ? value : (status ?? "—")}
      </p>
      <p className="text-xs text-muted-foreground mt-0.5">{label}</p>
    </div>
  );
}

function StatCard({ label, value, color, suffix }: {
  label: string; value: number; color?: string; suffix?: string;
}) {
  return (
    <div className="bg-livro-surface border border-livro-border rounded-lg p-3">
      <p className="text-xl font-bold font-mono" style={{ color: color ?? "#fff" }}>
        {typeof value === "number" ? value.toLocaleString() : value}{suffix}
      </p>
      <p className="text-[11px] text-muted-foreground mt-0.5">{label}</p>
    </div>
  );
}
