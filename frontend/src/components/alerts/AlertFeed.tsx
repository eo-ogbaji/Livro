"use client";

import { useEffect } from "react";
import { Bell, X, CheckCheck } from "lucide-react";
import { cn, ALERT_SEVERITY_CONFIG, ALERT_TYPE_LABELS } from "@/lib/utils";
import { useLiveStore } from "@/store";
import { alertsApi } from "@/lib/api";
import type { Alert } from "@/types";
import { formatDistanceToNow } from "date-fns";
import Link from "next/link";
import { toast } from "sonner";

interface Props {
  matchId?: string;
  maxHeight?: string;
}

export function AlertFeed({ matchId, maxHeight = "400px" }: Props) {
  const { alerts, markAlertRead, markAllRead, unreadCount } = useLiveStore();

  const filtered = matchId
    ? alerts.filter((a) => a.match_id === matchId)
    : alerts;

  useEffect(() => {
    if (filtered.length > 0 && !filtered[0].is_read) {
      const latest = filtered[0];
      const config = ALERT_SEVERITY_CONFIG[latest.severity];
      if (latest.severity === "critical" || latest.severity === "high") {
        toast(latest.title, {
          description: latest.message,
          duration: 6000,
          style: { borderLeft: `3px solid ${config.color}` },
        });
      }
    }
  }, [filtered.length]);

  const handleRead = async (alert: Alert) => {
    markAlertRead(alert.id);
    try { await alertsApi.markRead(alert.id); } catch {}
  };

  const handleMarkAll = async () => {
    markAllRead();
    try { await alertsApi.markAllRead(); } catch {}
  };

  return (
    <div className="flex flex-col h-full">
      {/* Header */}
      <div className="flex items-center justify-between px-4 py-2 border-b border-livro-border">
        <div className="flex items-center gap-2">
          <Bell className="h-4 w-4 text-livro-green" />
          <span className="text-sm font-medium text-white">Alerts</span>
          {unreadCount > 0 && (
            <span className="px-1.5 py-0.5 text-[10px] font-bold bg-livro-red/20 text-livro-red rounded-full">
              {unreadCount}
            </span>
          )}
        </div>
        {unreadCount > 0 && (
          <button onClick={handleMarkAll} className="flex items-center gap-1 text-xs text-muted-foreground hover:text-white transition-colors">
            <CheckCheck className="h-3.5 w-3.5" />
            All read
          </button>
        )}
      </div>

      {/* Alert list */}
      <div className="overflow-y-auto flex-1" style={{ maxHeight }}>
        {filtered.length === 0 ? (
          <div className="flex flex-col items-center justify-center h-32 text-muted-foreground">
            <Bell className="h-8 w-8 mb-2 opacity-30" />
            <p className="text-sm">No alerts yet</p>
          </div>
        ) : (
          <div className="divide-y divide-livro-border">
            {filtered.map((alert) => (
              <AlertItem key={alert.id} alert={alert} onRead={handleRead} />
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

function AlertItem({ alert, onRead }: { alert: Alert; onRead: (a: Alert) => void }) {
  const config = ALERT_SEVERITY_CONFIG[alert.severity];
  const typeLabel = ALERT_TYPE_LABELS[alert.alert_type];

  return (
    <div
      className={cn(
        "relative px-4 py-3 transition-all",
        alert.is_read ? "opacity-50" : "bg-white/2",
      )}
      style={{ borderLeft: `2px solid ${alert.is_read ? "transparent" : config.color}` }}
    >
      {/* Type badge + time */}
      <div className="flex items-center justify-between mb-1">
        <div className="flex items-center gap-2">
          <span
            className="px-1.5 py-0.5 text-[10px] font-bold rounded"
            style={{ color: config.color, background: config.bg }}
          >
            {config.label}
          </span>
          <span className="text-[10px] text-muted-foreground">{typeLabel}</span>
        </div>
        <div className="flex items-center gap-2">
          {alert.minute && (
            <span className="text-[10px] font-mono text-muted-foreground">{alert.minute}'</span>
          )}
          <span className="text-[10px] text-muted-foreground">
            {alert.created_at
              ? formatDistanceToNow(new Date(alert.created_at), { addSuffix: true })
              : ""}
          </span>
          {!alert.is_read && (
            <button onClick={() => onRead(alert)} className="text-muted-foreground hover:text-white">
              <X className="h-3 w-3" />
            </button>
          )}
        </div>
      </div>

      {/* Title */}
      <Link href={`/match/${alert.match_id}`}>
        <p className="text-sm font-semibold text-white hover:text-livro-green transition-colors">
          {alert.title}
        </p>
      </Link>

      {/* Message */}
      <p className="text-xs text-muted-foreground mt-1 leading-relaxed">{alert.message}</p>

      {/* Confidence */}
      {alert.confidence != null && (
        <div className="flex items-center gap-2 mt-2">
          <div className="flex-1 h-1 bg-white/10 rounded-full overflow-hidden">
            <div
              className="h-full rounded-full transition-all"
              style={{ width: `${alert.confidence * 100}%`, background: config.color }}
            />
          </div>
          <span className="text-[10px] font-mono" style={{ color: config.color }}>
            {(alert.confidence * 100).toFixed(0)}% conf
          </span>
        </div>
      )}
    </div>
  );
}
