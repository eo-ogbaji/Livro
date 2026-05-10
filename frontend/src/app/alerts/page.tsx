"use client";

import { useQuery } from "@tanstack/react-query";
import { alertsApi } from "@/lib/api";
import { AlertFeed } from "@/components/alerts/AlertFeed";
import { Navbar } from "@/components/layout/Navbar";
import { Bell, Filter } from "lucide-react";
import { useState } from "react";
import { useLiveStore } from "@/store";
import type { AlertSeverity, AlertType } from "@/types";
import { ALERT_SEVERITY_CONFIG, ALERT_TYPE_LABELS } from "@/lib/utils";
import { cn } from "@/lib/utils";

export default function AlertsPage() {
  const { alerts } = useLiveStore();

  // Stats
  const critical = alerts.filter((a) => a.severity === "critical").length;
  const high = alerts.filter((a) => a.severity === "high").length;
  const momentum = alerts.filter((a) => a.alert_type === "HIGH_MOMENTUM_SWING").length;
  const goals = alerts.filter((a) => a.alert_type === "POSSIBLE_NEXT_GOAL").length;

  return (
    <>
      <Navbar />
      <div className="pt-14 min-h-screen bg-livro-darker">
        <div className="max-w-[1200px] mx-auto px-4 py-6">
          <h1 className="text-2xl font-bold text-white flex items-center gap-2 mb-6">
            <Bell className="h-6 w-6 text-livro-green" />
            Alert Intelligence Feed
          </h1>

          {/* Stats bar */}
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3 mb-6">
            <StatCard label="Critical" value={critical} color="#FF3B3B" />
            <StatCard label="High" value={high} color="#FF8C00" />
            <StatCard label="Momentum Swings" value={momentum} color="#FFB800" />
            <StatCard label="Goal Alerts" value={goals} color="#00FF87" />
          </div>

          <div className="bg-livro-surface border border-livro-border rounded-xl overflow-hidden">
            <AlertFeed maxHeight="calc(100vh - 300px)" />
          </div>
        </div>
      </div>
    </>
  );
}

function StatCard({ label, value, color }: { label: string; value: number; color: string }) {
  return (
    <div className="bg-livro-surface border border-livro-border rounded-lg p-4">
      <div className="text-2xl font-bold font-mono" style={{ color }}>{value}</div>
      <div className="text-xs text-muted-foreground mt-1">{label}</div>
    </div>
  );
}
