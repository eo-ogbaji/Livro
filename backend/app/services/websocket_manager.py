"""
WebSocket connection manager with Redis pub/sub.
Supports per-match channels and global broadcast.
"""
import asyncio
import json
from collections import defaultdict
from typing import Any, Dict, Optional, Set

import redis.asyncio as aioredis
from fastapi import WebSocket
from starlette.websockets import WebSocketState

from app.core.logging import logger
from app.db.redis_client import get_redis, match_channel, ALERTS_CHANNEL, GLOBAL_CHANNEL


class ConnectionManager:
    def __init__(self):
        # match_id -> set of connected WebSockets
        self._match_connections: Dict[str, Set[WebSocket]] = defaultdict(set)
        # Global connections (receive all alerts)
        self._global_connections: Set[WebSocket] = set()
        self._lock = asyncio.Lock()

    async def connect_match(self, websocket: WebSocket, match_id: str) -> None:
        await websocket.accept()
        async with self._lock:
            self._match_connections[match_id].add(websocket)
        logger.debug("ws_connected_match", match_id=match_id)

    async def connect_global(self, websocket: WebSocket) -> None:
        await websocket.accept()
        async with self._lock:
            self._global_connections.add(websocket)
        logger.debug("ws_connected_global")

    async def disconnect(self, websocket: WebSocket, match_id: Optional[str] = None) -> None:
        async with self._lock:
            if match_id:
                self._match_connections[match_id].discard(websocket)
                if not self._match_connections[match_id]:
                    del self._match_connections[match_id]
            else:
                self._global_connections.discard(websocket)
        logger.debug("ws_disconnected", match_id=match_id)

    async def broadcast_match(self, match_id: str, data: Any) -> None:
        """Send data to all clients watching a specific match."""
        dead: Set[WebSocket] = set()
        payload = json.dumps(data, default=str)
        async with self._lock:
            conns = set(self._match_connections.get(match_id, set()))
        for ws in conns:
            try:
                if ws.client_state == WebSocketState.CONNECTED:
                    await ws.send_text(payload)
                else:
                    dead.add(ws)
            except Exception:
                dead.add(ws)
        if dead:
            async with self._lock:
                self._match_connections[match_id] -= dead

    async def broadcast_global(self, data: Any) -> None:
        """Send data to all globally connected clients."""
        dead: Set[WebSocket] = set()
        payload = json.dumps(data, default=str)
        async with self._lock:
            conns = set(self._global_connections)
        for ws in conns:
            try:
                if ws.client_state == WebSocketState.CONNECTED:
                    await ws.send_text(payload)
                else:
                    dead.add(ws)
            except Exception:
                dead.add(ws)
        if dead:
            async with self._lock:
                self._global_connections -= dead

    @property
    def active_match_count(self) -> int:
        return len(self._match_connections)

    @property
    def total_connections(self) -> int:
        total = sum(len(v) for v in self._match_connections.values())
        return total + len(self._global_connections)


# Singleton instance
manager = ConnectionManager()


class RedisPubSubBridge:
    """
    Subscribes to Redis pub/sub channels and forwards messages
    to the WebSocket connection manager.
    """

    def __init__(self, ws_manager: ConnectionManager):
        self.ws_manager = ws_manager
        self._running = False

    async def start(self) -> None:
        self._running = True
        redis = await get_redis()
        pubsub = redis.pubsub()
        await pubsub.psubscribe("livro:match:*", ALERTS_CHANNEL, GLOBAL_CHANNEL)
        logger.info("redis_pubsub_started")

        try:
            async for message in pubsub.listen():
                if not self._running:
                    break
                if message["type"] not in ("message", "pmessage"):
                    continue
                try:
                    data = json.loads(message["data"])
                    channel = message.get("channel") or message.get("pattern", "")

                    if channel == ALERTS_CHANNEL or channel == GLOBAL_CHANNEL:
                        await self.ws_manager.broadcast_global(data)
                    elif "livro:match:" in channel:
                        match_id = channel.split("livro:match:")[-1]
                        await self.ws_manager.broadcast_match(match_id, data)
                        # Also broadcast to global subscribers
                        await self.ws_manager.broadcast_global(data)
                except Exception as e:
                    logger.error("pubsub_message_error", error=str(e))
        finally:
            await pubsub.unsubscribe()
            await redis.aclose()

    def stop(self) -> None:
        self._running = False
