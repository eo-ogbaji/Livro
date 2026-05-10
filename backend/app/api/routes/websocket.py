from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Query
from app.core.security import get_ws_user
from app.services.websocket_manager import manager

router = APIRouter(tags=["websocket"])


@router.websocket("/ws/match/{match_id}")
async def ws_match(
    websocket: WebSocket,
    match_id: str,
    token: str = Query(...),
):
    """WebSocket endpoint for a specific match. Requires valid JWT token."""
    user = get_ws_user(token)
    if not user:
        await websocket.close(code=4001)
        return

    await manager.connect_match(websocket, match_id)
    try:
        while True:
            # Keep-alive: wait for client pings or disconnects
            data = await websocket.receive_text()
            if data == "ping":
                await websocket.send_text('{"type":"pong"}')
    except WebSocketDisconnect:
        await manager.disconnect(websocket, match_id=match_id)


@router.websocket("/ws/global")
async def ws_global(
    websocket: WebSocket,
    token: str = Query(...),
):
    """WebSocket endpoint for global alerts feed."""
    user = get_ws_user(token)
    if not user:
        await websocket.close(code=4001)
        return

    await manager.connect_global(websocket)
    try:
        while True:
            data = await websocket.receive_text()
            if data == "ping":
                await websocket.send_text('{"type":"pong"}')
    except WebSocketDisconnect:
        await manager.disconnect(websocket)
