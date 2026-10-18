"""
WebSocket route for real-time analysis progress updates.
WS /ws/progress/{session_id}
"""
import asyncio
import logging
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from api.ingestion import register_progress_queue, unregister_progress_queue

logger = logging.getLogger(__name__)
router = APIRouter(tags=["websocket"])


@router.websocket("/ws/progress/{session_id}")
async def progress_websocket(websocket: WebSocket, session_id: str):
    """WebSocket endpoint for real-time analysis progress."""
    await websocket.accept()
    queue: asyncio.Queue = asyncio.Queue()
    register_progress_queue(session_id, queue)

    try:
        while True:
            # Wait for progress messages with timeout
            try:
                msg = await asyncio.wait_for(queue.get(), timeout=30.0)
                await websocket.send_json(msg)
                # Check if analysis is done
                if msg.get("message", "").startswith("✅ DONE") or msg.get("message", "").startswith("❌ FAILED"):
                    break
            except asyncio.TimeoutError:
                # Send heartbeat
                await websocket.send_json({"type": "heartbeat", "session_id": session_id})
    except WebSocketDisconnect:
        logger.info(f"WebSocket disconnected for session {session_id}")
    finally:
        unregister_progress_queue(session_id, queue)
