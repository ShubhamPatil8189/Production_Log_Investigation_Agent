"""
Upload + ingestion routes.
POST /api/upload   — upload log file and trigger full analysis
POST /api/api-source — register and poll an external API log source
GET  /api/sessions  — list all log sessions
GET  /api/sessions/{id} — get session detail
"""
import uuid
import logging
from datetime import datetime
from typing import List

from fastapi import APIRouter, UploadFile, File, HTTPException, BackgroundTasks
from fastapi.responses import JSONResponse

from db.database import get_db
from db.models import LogSession, APISourceConfig, UploadResponse
from reports.pipeline import run_full_analysis

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["ingestion"])

# Active WebSocket connections for progress updates (session_id → list of queues)
_progress_queues: dict = {}


async def _send_progress(session_id: str, msg: str):
    """Send progress message to registered WebSocket queues."""
    if session_id in _progress_queues:
        for q in _progress_queues[session_id]:
            try:
                await q.put({"type": "progress", "message": msg, "session_id": session_id})
            except Exception:
                pass


def register_progress_queue(session_id: str, queue):
    if session_id not in _progress_queues:
        _progress_queues[session_id] = []
    _progress_queues[session_id].append(queue)


def unregister_progress_queue(session_id: str, queue):
    if session_id in _progress_queues:
        _progress_queues[session_id] = [q for q in _progress_queues[session_id] if q is not queue]


async def _run_analysis_task(content: str, session_id: str):
    """Background task for full analysis."""
    db = get_db()
    try:
        await db.sessions.update_one(
            {"session_id": session_id},
            {"$set": {"status": "processing"}}
        )

        result = await run_full_analysis(
            content=content,
            session_id=session_id,
            db=db,
            ws_callback=lambda msg: _send_progress(session_id, msg)
        )

        await db.sessions.update_one(
            {"session_id": session_id},
            {"$set": {
                "status": "completed",
                "total_lines": result["total_logs"],
                "processed_lines": result["total_logs"],
                "anomaly_count": result["anomaly_count"],
                "completed_at": datetime.utcnow(),
            }}
        )
        await _send_progress(session_id, f"✅ DONE:{result['anomaly_count']}:{result['report_count']}")
    except Exception as e:
        logger.error(f"Analysis failed for session {session_id}: {e}")
        await db.sessions.update_one(
            {"session_id": session_id},
            {"$set": {"status": "failed", "error": str(e), "completed_at": datetime.utcnow()}}
        )
        await _send_progress(session_id, f"❌ FAILED:{str(e)}")


@router.post("/upload", response_model=UploadResponse)
async def upload_log_file(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
):
    """Upload a log file and trigger background analysis."""
    # Validate file type
    allowed_extensions = {".log", ".txt", ".csv", ".json", ".gz"}
    filename = file.filename or "unknown.log"
    ext = "." + filename.rsplit(".", 1)[-1].lower() if "." in filename else ".log"
    if ext not in allowed_extensions:
        raise HTTPException(400, f"Unsupported file type: {ext}")

    # Read content
    content_bytes = await file.read()
    if len(content_bytes) > 100 * 1024 * 1024:  # 100MB limit
        raise HTTPException(413, "File too large (max 100MB)")

    try:
        content = content_bytes.decode("utf-8", errors="replace")
    except Exception as e:
        raise HTTPException(400, f"Failed to decode file: {e}")

    session_id = str(uuid.uuid4())
    db = get_db()

    # Create session record
    session_doc = {
        "session_id": session_id,
        "name": filename,
        "source": "file",
        "total_lines": len(content.splitlines()),
        "processed_lines": 0,
        "anomaly_count": 0,
        "status": "pending",
        "created_at": datetime.utcnow(),
        "completed_at": None,
        "error": None,
    }
    await db.sessions.insert_one(session_doc)

    # Kick off background analysis
    background_tasks.add_task(_run_analysis_task, content, session_id)

    return UploadResponse(
        session_id=session_id,
        message="Log file uploaded. Analysis started in background.",
        filename=filename
    )


@router.get("/sessions", response_model=List[dict])
async def list_sessions():
    """List all log analysis sessions."""
    db = get_db()
    sessions = await db.sessions.find(
        {}, {"_id": 0}
    ).sort("created_at", -1).limit(50).to_list(50)
    return sessions


@router.get("/sessions/{session_id}")
async def get_session(session_id: str):
    """Get a specific session with summary stats."""
    db = get_db()
    session = await db.sessions.find_one({"session_id": session_id}, {"_id": 0})
    if not session:
        raise HTTPException(404, "Session not found")
    return session


@router.delete("/sessions/{session_id}")
async def delete_session(session_id: str):
    """Delete a session and all its data."""
    db = get_db()
    await db.sessions.delete_one({"session_id": session_id})
    await db.logs.delete_many({"session_id": session_id})
    await db.anomalies.delete_many({"session_id": session_id})
    await db.incidents.delete_many({"session_id": session_id})
    await db.reports.delete_many({"session_id": session_id})
    return {"message": "Session deleted"}
