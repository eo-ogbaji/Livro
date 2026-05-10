import { type ClassValue, clsx } from "clsx";
import { twMerge } from "tailwind-merge";
import type { AlertSeverity, AlertType } from "@/types";

export function cn(...inputs: ClassValue[]) {
  return twMerge(clsx(inputs));
}

export function fmtPct(value: number | null | undefined, decimals = 0): string {
  if (value == null) return "—";
  return `${(value * 100).toFixed(decimals)}%`;
}

export function fmtOdds(prob: number | null | undefined): string {
  if (!prob || prob <= 0) return "—";
  return (1 / prob).toFixed(2);
}

export function momentumColor(value: number): string {
  if (value >= 0.7) return "#00FF87";
  if (value >= 0.5) return "#FFB800";
  return "#FF3B3B";
}

export function momentumLabel(delta: number): string {
  if (delta > 0.4) return "Strong Home";
  if (delta > 0.2) return "Home Leaning";
  if (delta > -0.2) return "Balanced";
  if (delta > -0.4) return "Away Leaning";
  return "Strong Away";
}

export const ALERT_SEVERITY_CONFIG: Record<AlertSeverity, { color: string; bg: string; label: string }> = {
  critical: { color: "#FF3B3B", bg: "rgba(255,59,59,0.15)", label: "CRITICAL" },
  high: { color: "#FF8C00", bg: "rgba(255,140,0,0.15)", label: "HIGH" },
  medium: { color: "#FFB800", bg: "rgba(255,184,0,0.15)", label: "MEDIUM" },
  low: { color: "#6B7280", bg: "rgba(107,114,128,0.15)", label: "LOW" },
};

export const ALERT_TYPE_LABELS: Record<AlertType, string> = {
  HIGH_MOMENTUM_SWING: "Momentum Swing",
  POSSIBLE_NEXT_GOAL: "Next Goal",
  OVER_VALUE_DETECTED: "Over Value",
  DEFENSIVE_COLLAPSE: "Defensive Collapse",
  COMEBACK_POTENTIAL: "Comeback",
  ODDS_DRIFT: "Odds Drift",
  FAKE_PRESSURE: "Fake Pressure",
};

export function formatMinute(minute: number, status: string): string {
  if (status === "halftime") return "HT";
  if (status === "finished") return "FT";
  return `${minute}'`;
}

export function getToken(): string | null {
  if (typeof window === "undefined") return null;
  return localStorage.getItem("livro_token");
}

export function setToken(token: string): void {
  localStorage.setItem("livro_token", token);
}

export function clearToken(): void {
  localStorage.removeItem("livro_token");
}
