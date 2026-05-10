import axios from "axios";
import type { MatchSummary, MatchDetail, Alert, MomentumHistoryPoint, LiveStats, SystemHealth, SystemStats } from "@/types";

const api = axios.create({
  baseURL: "/api",
  headers: { "Content-Type": "application/json" },
});

// Attach JWT token
api.interceptors.request.use((config) => {
  const token = typeof window !== "undefined" ? localStorage.getItem("livro_token") : null;
  if (token) config.headers.Authorization = `Bearer ${token}`;
  return config;
});

// Auth
export const authApi = {
  login: (email: string, password: string) =>
    api.post<{ access_token: string }>("/auth/login", { email, password }),
  register: (email: string, password: string) =>
    api.post<{ access_token: string }>("/auth/register", { email, password }),
};

// Matches
export const matchesApi = {
  getLive: () => api.get<MatchSummary[]>("/matches/live").then((r) => r.data),
  getDetail: (id: string) => api.get<MatchDetail>(`/matches/${id}`).then((r) => r.data),
  getMomentumHistory: (id: string) =>
    api.get<MomentumHistoryPoint[]>(`/matches/${id}/momentum-history`).then((r) => r.data),
  getStatsHistory: (id: string) =>
    api.get<LiveStats[]>(`/matches/${id}/stats-history`).then((r) => r.data),
};

// Alerts
export const alertsApi = {
  list: (params?: { match_id?: string; severity?: string; unread_only?: boolean; limit?: number }) =>
    api.get<Alert[]>("/alerts", { params }).then((r) => r.data),
  markRead: (id: string) => api.post(`/alerts/${id}/read`),
  markAllRead: () => api.post("/alerts/read-all"),
};

// Admin
export const adminApi = {
  health: () => api.get<SystemHealth>("/admin/health").then((r) => r.data),
  stats: () => api.get<SystemStats>("/admin/stats").then((r) => r.data),
  flushCache: () => api.post("/admin/cache/flush"),
  ingestionStatus: () => api.get("/admin/ingestion/status").then((r) => r.data),
};
