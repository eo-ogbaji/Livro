"use client";

import { useEffect, useRef } from "react";
import { createGlobalWs, createMatchWs, LiveWebSocket } from "@/lib/websocket";
import { useLiveStore } from "@/store";
import type { WsMessage, WsMatchUpdate, WsAlert } from "@/types";

export function useGlobalWebSocket(token: string | null) {
  const wsRef = useRef<LiveWebSocket | null>(null);
  const { updateMatch, addAlert, setConnected } = useLiveStore();

  useEffect(() => {
    if (!token) return;

    const onMessage = (msg: WsMessage) => {
      if (msg.type === "match_update") {
        updateMatch(msg as WsMatchUpdate);
      } else if (msg.type === "alert") {
        const alertMsg = msg as WsAlert;
        addAlert({
          id: alertMsg.id,
          match_id: alertMsg.match_id,
          minute: alertMsg.minute,
          alert_type: alertMsg.alert_type,
          severity: alertMsg.severity,
          title: alertMsg.title,
          message: alertMsg.message,
          confidence: alertMsg.confidence,
          supporting_stats: alertMsg.supporting_stats,
          is_read: false,
          created_at: alertMsg.timestamp,
        });
      }
    };

    const ws = createGlobalWs(token, onMessage, setConnected);
    wsRef.current = ws;
    ws.connect();

    return () => {
      ws.destroy();
      wsRef.current = null;
    };
  }, [token, updateMatch, addAlert, setConnected]);
}

export function useMatchWebSocket(matchId: string | null, token: string | null) {
  const wsRef = useRef<LiveWebSocket | null>(null);
  const { updateMatch, addAlert } = useLiveStore();

  useEffect(() => {
    if (!matchId || !token) return;

    const onMessage = (msg: WsMessage) => {
      if (msg.type === "match_update") {
        updateMatch(msg as WsMatchUpdate);
      } else if (msg.type === "alert") {
        const alertMsg = msg as WsAlert;
        addAlert({
          id: alertMsg.id,
          match_id: alertMsg.match_id,
          minute: alertMsg.minute,
          alert_type: alertMsg.alert_type,
          severity: alertMsg.severity,
          title: alertMsg.title,
          message: alertMsg.message,
          confidence: alertMsg.confidence,
          supporting_stats: alertMsg.supporting_stats,
          is_read: false,
          created_at: alertMsg.timestamp,
        });
      }
    };

    const ws = createMatchWs(matchId, token, onMessage);
    wsRef.current = ws;
    ws.connect();

    return () => {
      ws.destroy();
      wsRef.current = null;
    };
  }, [matchId, token, updateMatch, addAlert]);
}
