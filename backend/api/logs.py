"""
Log query routes.
GET /api/logs          — paginated log entries
GET /api/logs/anomalies — anomalous entries only
GET /api/incidents     — incident groups
GET /api/reports       — RCA reports
GET /api/reports/{id}  — single report detail
GET /api/stats         — dashboard stats
"""
import logging
from typing import Optional
from fastapi import APIRouter, Query, HTTPException
from bson import ObjectId

from db.database import get_db

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["logs"])


def _clean_doc(doc: dict) -> dict:
    """Convert ObjectId and datetime to strings for JSON serialization."""
    if doc is None:
        return {}
    result = {}
    for k, v in doc.items():
        if isinstance(v, ObjectId):
            result[k] = str(v)
        elif hasattr(v, "isoformat"):
            result[k] = v.isoformat()
        elif isinstance(v, list):
            result[k] = [_clean_doc(i) if isinstance(i, dict) else str(i) if isinstance(i, ObjectId) else i for i in v]
        elif isinstance(v, dict):
            result[k] = _clean_doc(v)
        else:
            result[k] = v
    return result


@router.get("/logs")
async def get_logs(
    session_id: str = Query(...),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=500),
    level: Optional[str] = None,
    service: Optional[str] = None,
    search: Optional[str] = None,
    anomaly_only: bool = False,
):
    """Get paginated log entries for a session."""
    db = get_db()
    query = {"session_id": session_id}
    if level:
        query["level"] = level.upper()
    if service:
        query["service"] = service
    if anomaly_only:
        query["is_anomaly"] = True
    if search:
        query["$or"] = [
            {"message": {"$regex": search, "$options": "i"}},
            {"service": {"$regex": search, "$options": "i"}},
        ]

    skip = (page - 1) * page_size
    total = await db.logs.count_documents(query)
    docs = await db.logs.find(query).sort("line_number", 1).skip(skip).limit(page_size).to_list(page_size)

    return {
        "total": total,
        "page": page,
        "page_size": page_size,
        "pages": (total + page_size - 1) // page_size,
        "logs": [_clean_doc(d) for d in docs],
    }


@router.get("/logs/anomalies")
async def get_anomalies(
    session_id: str = Query(...),
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
    min_score: float = Query(0.0, ge=0.0, le=1.0),
):
    """Get anomalous log entries sorted by anomaly score."""
    db = get_db()
    query = {"session_id": session_id, "is_anomaly": True, "anomaly_score": {"$gte": min_score}}
    skip = (page - 1) * page_size
    total = await db.logs.count_documents(query)
    docs = await db.logs.find(query).sort("anomaly_score", -1).skip(skip).limit(page_size).to_list(page_size)
    return {
        "total": total,
        "page": page,
        "pages": (total + page_size - 1) // page_size,
        "anomalies": [_clean_doc(d) for d in docs],
    }


@router.get("/incidents")
async def get_incidents(
    session_id: str = Query(...),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    """Get incident groups for a session."""
    db = get_db()
    query = {"session_id": session_id}
    skip = (page - 1) * page_size
    total = await db.incidents.count_documents(query)
    docs = await db.incidents.find(query).sort("created_at", -1).skip(skip).limit(page_size).to_list(page_size)
    return {
        "total": total,
        "page": page,
        "pages": (total + page_size - 1) // page_size,
        "incidents": [_clean_doc(d) for d in docs],
    }


@router.get("/reports")
async def get_reports(
    session_id: Optional[str] = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
):
    """Get RCA reports, optionally filtered by session."""
    db = get_db()
    query = {}
    if session_id:
        query["session_id"] = session_id
    skip = (page - 1) * page_size
    total = await db.reports.count_documents(query)
    docs = await db.reports.find(query).sort("created_at", -1).skip(skip).limit(page_size).to_list(page_size)
    return {
        "total": total,
        "page": page,
        "pages": (total + page_size - 1) // page_size,
        "reports": [_clean_doc(d) for d in docs],
    }


@router.get("/reports/{report_id}")
async def get_report(report_id: str):
    """Get a specific RCA report by ID."""
    db = get_db()
    try:
        doc = await db.reports.find_one({"_id": ObjectId(report_id)})
    except Exception:
        raise HTTPException(400, "Invalid report ID")
    if not doc:
        raise HTTPException(404, "Report not found")
    return _clean_doc(doc)


@router.get("/stats")
async def get_dashboard_stats(session_id: Optional[str] = None):
    """Get aggregate statistics for the dashboard."""
    db = get_db()

    if session_id:
        log_query = {"session_id": session_id}
    else:
        log_query = {}

    total_logs = await db.logs.count_documents(log_query)
    total_anomalies = await db.logs.count_documents({**log_query, "is_anomaly": True})
    total_sessions = await db.sessions.count_documents({})
    total_reports = await db.reports.count_documents({})

    # Level distribution
    pipeline = [
        {"$match": log_query},
        {"$group": {"_id": "$level", "count": {"$sum": 1}}},
    ]
    level_dist_raw = await db.logs.aggregate(pipeline).to_list(20)
    level_distribution = {d["_id"]: d["count"] for d in level_dist_raw}

    # Top services by anomaly count
    anomaly_query = {**log_query, "is_anomaly": True}
    svc_pipeline = [
        {"$match": anomaly_query},
        {"$group": {"_id": "$service", "count": {"$sum": 1}}},
        {"$sort": {"count": -1}},
        {"$limit": 10},
    ]
    top_services_raw = await db.logs.aggregate(svc_pipeline).to_list(10)
    top_services = [{"service": d["_id"] or "unknown", "anomalies": d["count"]} for d in top_services_raw]

    # Recent sessions
    recent_sessions = await db.sessions.find(
        {}, {"_id": 0}
    ).sort("created_at", -1).limit(5).to_list(5)

    return {
        "total_logs": total_logs,
        "total_anomalies": total_anomalies,
        "anomaly_rate": round(total_anomalies / max(total_logs, 1) * 100, 2),
        "total_sessions": total_sessions,
        "total_reports": total_reports,
        "level_distribution": level_distribution,
        "top_services_by_anomaly": top_services,
        "recent_sessions": [_clean_doc(s) for s in recent_sessions],
    }
