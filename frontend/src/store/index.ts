import { create } from "zustand";
import { immer } from "zustand/middleware/immer";
import type { Alert, WsMatchUpdate, MatchSummary } from "@/types";

interface LiveMatchesState {
  liveMatches: Record<string, WsMatchUpdate>;  // by match_id
  alerts: Alert[];
  unreadCount: number;
  isConnected: boolean;
  watchlist: Set<string>;
}

interface LiveMatchesActions {
  updateMatch: (update: WsMatchUpdate) => void;
  addAlert: (alert: Alert) => void;
  markAlertRead: (id: string) => void;
  markAllRead: () => void;
  setConnected: (connected: boolean) => void;
  addToWatchlist: (matchId: string) => void;
  removeFromWatchlist: (matchId: string) => void;
}

export const useLiveStore = create<LiveMatchesState & LiveMatchesActions>()(
  immer((set) => ({
    liveMatches: {},
    alerts: [],
    unreadCount: 0,
    isConnected: false,
    watchlist: new Set(),

    updateMatch: (update) =>
      set((state) => {
        state.liveMatches[update.match_id] = update;
      }),

    addAlert: (alert) =>
      set((state) => {
        // Deduplicate
        if (state.alerts.find((a) => a.id === alert.id)) return;
        state.alerts.unshift(alert);
        if (state.alerts.length > 200) state.alerts = state.alerts.slice(0, 200);
        if (!alert.is_read) state.unreadCount++;
      }),

    markAlertRead: (id) =>
      set((state) => {
        const alert = state.alerts.find((a) => a.id === id);
        if (alert && !alert.is_read) {
          alert.is_read = true;
          state.unreadCount = Math.max(0, state.unreadCount - 1);
        }
      }),

    markAllRead: () =>
      set((state) => {
        state.alerts.forEach((a) => (a.is_read = true));
        state.unreadCount = 0;
      }),

    setConnected: (connected) =>
      set((state) => {
        state.isConnected = connected;
      }),

    addToWatchlist: (matchId) =>
      set((state) => {
        state.watchlist.add(matchId);
      }),

    removeFromWatchlist: (matchId) =>
      set((state) => {
        state.watchlist.delete(matchId);
      }),
  }))
);

interface AuthState {
  token: string | null;
  isAuthenticated: boolean;
}

interface AuthActions {
  setToken: (token: string) => void;
  logout: () => void;
}

export const useAuthStore = create<AuthState & AuthActions>()((set) => ({
  token: typeof window !== "undefined" ? localStorage.getItem("livro_token") : null,
  isAuthenticated: typeof window !== "undefined" ? !!localStorage.getItem("livro_token") : false,

  setToken: (token) => {
    localStorage.setItem("livro_token", token);
    set({ token, isAuthenticated: true });
  },

  logout: () => {
    localStorage.removeItem("livro_token");
    set({ token: null, isAuthenticated: false });
  },
}));
