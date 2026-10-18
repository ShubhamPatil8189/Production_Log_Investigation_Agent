from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from datetime import datetime
from enum import Enum


class LogLevel(str, Enum):
    DEBUG = "DEBUG"
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"
    CRITICAL = "CRITICAL"
    UNKNOWN = "UNKNOWN"


class LogEntry(BaseModel):
    id: Optional[str] = None
    session_id: str
    raw_text: str
    timestamp: Optional[datetime] = None
    level: LogLevel = LogLevel.UNKNOWN
    service: Optional[str] = None
    message: str = ""
    host: Optional[str] = None
    trace_id: Optional[str] = None
    extra_fields: Dict[str, Any] = {}
    is_anomaly: bool = False
    anomaly_score: float = 0.0
    embedding_id: Optional[str] = None
    line_number: int = 0


class LogSession(BaseModel):
    id: Optional[str] = None
    name: str
    source: str  # "file" | "api"
    total_lines: int = 0
    processed_lines: int = 0
    anomaly_count: int = 0
    status: str = "pending"  # pending | processing | completed | failed
    created_at: datetime = Field(default_factory=datetime.utcnow)
    completed_at: Optional[datetime] = None
    error: Optional[str] = None


class AnomalyRecord(BaseModel):
    id: Optional[str] = None
    session_id: str
    log_id: str
    timestamp: Optional[datetime] = None
    score: float
    level: str
    service: Optional[str] = None
    message: str
    cluster_id: Optional[str] = None


class IncidentGroup(BaseModel):
    id: Optional[str] = None
    session_id: str
    anomaly_ids: List[str] = []
    services: List[str] = []
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    severity: str = "medium"
    error_types: List[str] = []
    similar_past_incidents: List[Dict[str, Any]] = []
    created_at: datetime = Field(default_factory=datetime.utcnow)


class RCAReport(BaseModel):
    id: Optional[str] = None
    session_id: str
    incident_id: str
    summary: str = ""
    root_cause: str = ""
    confidence: float = 0.0
    affected_services: List[str] = []
    timeline: List[Dict[str, Any]] = []
    recommended_actions: List[str] = []
    similar_incidents: List[Dict[str, Any]] = []
    raw_llm_response: str = ""
    created_at: datetime = Field(default_factory=datetime.utcnow)


class UploadResponse(BaseModel):
    session_id: str
    message: str
    filename: str


class AnalysisRequest(BaseModel):
    session_id: str


class APISourceConfig(BaseModel):
    name: str
    url: str
    api_key: Optional[str] = None
    poll_interval_seconds: int = 60
    headers: Dict[str, str] = {}
    log_format: str = "json"  # json | text
