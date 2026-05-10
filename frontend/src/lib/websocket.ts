import type { WsMessage } from "@/types";

const WS_BASE = process.env.NEXT_PUBLIC_WS_URL || "ws://localhost:8000";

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
