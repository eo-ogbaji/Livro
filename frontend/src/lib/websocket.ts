import type { WsMessage } from "@/types";

/**
 * Derive the WebSocket base URL from env or from the current page origin.
 * If NEXT_PUBLIC_WS_URL is set, use it directly.
 * Otherwise, mirror the page's scheme (https → wss, http → ws) and host.
 * This lets the frontend work on Vercel without hardcoding the WS URL.
 */
function getWsBase(): string {
  if (process.env.NEXT_PUBLIC_WS_URL) return process.env.NEXT_PUBLIC_WS_URL;
  if (typeof window === "undefined") return "ws://localhost:8000";
  const scheme = window.location.protocol === "https:" ? "wss" : "ws";
  // In production the WS backend is a separate host; fall back to same-origin
  // which works when Nginx proxies /ws/* to the backend.
  return `${scheme}://${window.location.host}`;
}

const WS_BASE = getWsBase();

export class LiveWebSocket {
  private ws: WebSocket | null = null;
  private reconnectTimer: ReturnType<typeof setTimeout> | null = null;
  private reconnectDelay = 1000;
  private maxDelay = 30000;
  private _destroyed = false;

  constructor(
    private readonly url: string,
    private readonly onMessage: (msg: WsMessage) => void,
    private readonly onConnectionChange?: (connected: boolean) => void,
  ) {}

  connect(): void {
    if (this._destroyed) return;
    try {
      this.ws = new WebSocket(this.url);

      this.ws.onopen = () => {
        this.reconnectDelay = 1000;
        this.onConnectionChange?.(true);
        this._startPing();
      };

      this.ws.onmessage = (event) => {
        try {
          const msg = JSON.parse(event.data) as WsMessage;
          this.onMessage(msg);
        } catch {
          // ignore malformed messages
        }
      };

      this.ws.onclose = () => {
        this.onConnectionChange?.(false);
        if (!this._destroyed) this._scheduleReconnect();
      };

      this.ws.onerror = () => {
        this.ws?.close();
      };
    } catch {
      this._scheduleReconnect();
    }
  }

  send(data: string): void {
    if (this.ws?.readyState === WebSocket.OPEN) {
      this.ws.send(data);
    }
  }

  destroy(): void {
    this._destroyed = true;
    if (this.reconnectTimer) clearTimeout(this.reconnectTimer);
    this.ws?.close();
    this.ws = null;
  }

  private _scheduleReconnect(): void {
    if (this._destroyed) return;
    this.reconnectTimer = setTimeout(() => {
      this.reconnectDelay = Math.min(this.reconnectDelay * 1.5, this.maxDelay);
      this.connect();
    }, this.reconnectDelay);
  }

  private _pingTimer: ReturnType<typeof setInterval> | null = null;
  private _startPing(): void {
    if (this._pingTimer) clearInterval(this._pingTimer);
    this._pingTimer = setInterval(() => {
      this.send("ping");
    }, 25000);
  }
}

export function createMatchWs(matchId: string, token: string, onMessage: (msg: WsMessage) => void, onConnChange?: (c: boolean) => void) {
  const url = `${WS_BASE}/ws/match/${matchId}?token=${token}`;
  return new LiveWebSocket(url, onMessage, onConnChange);
}

export function createGlobalWs(token: string, onMessage: (msg: WsMessage) => void, onConnChange?: (c: boolean) => void) {
  const url = `${WS_BASE}/ws/global?token=${token}`;
  return new LiveWebSocket(url, onMessage, onConnChange);
}
