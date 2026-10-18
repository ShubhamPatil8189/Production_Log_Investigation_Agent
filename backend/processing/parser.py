import re
import json
import pandas as pd
from datetime import datetime
from typing import List, Optional, Dict, Any
import logging

logger = logging.getLogger(__name__)

# ── Timestamp patterns ────────────────────────────────────────────────────────
TIMESTAMP_PATTERNS = [
    (r'\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})?', '%Y-%m-%dT%H:%M:%S'),
    (r'\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}', '%Y-%m-%d %H:%M:%S'),
    (r'\w{3}\s+\d{1,2} \d{2}:\d{2}:\d{2}', '%b %d %H:%M:%S'),
    (r'\d{2}/\w{3}/\d{4}:\d{2}:\d{2}:\d{2}', '%d/%b/%Y:%H:%M:%S'),
    (r'\d{10,13}', None),  # Unix timestamp
]

# ── Log level patterns ────────────────────────────────────────────────────────
LEVEL_PATTERN = re.compile(
    r'\b(DEBUG|INFO|WARN(?:ING)?|ERROR|CRITICAL|FATAL|TRACE|NOTICE)\b',
    re.IGNORECASE
)

LEVEL_MAP = {
    'WARN': 'WARNING', 'WARNING': 'WARNING',
    'FATAL': 'CRITICAL', 'CRITICAL': 'CRITICAL',
    'ERROR': 'ERROR', 'INFO': 'INFO',
    'DEBUG': 'DEBUG', 'TRACE': 'DEBUG',
    'NOTICE': 'INFO',
}

# ── Service/host patterns ─────────────────────────────────────────────────────
SERVICE_PATTERN = re.compile(
    r'(?:service[=: ]+|app[=: ]+|component[=: ]+|module[=: ]+)([a-zA-Z0-9_\-]+)',
    re.IGNORECASE
)
HOST_PATTERN = re.compile(
    r'(?:host[=: ]+|server[=: ]+|node[=: ]+)([a-zA-Z0-9_\-\.]+)',
    re.IGNORECASE
)
TRACE_PATTERN = re.compile(
    r'(?:trace[_-]?id[=: ]+|traceid[=: ]+|span[_-]?id[=: ]+)([a-f0-9\-]+)',
    re.IGNORECASE
)

# ── Common log formats ────────────────────────────────────────────────────────
FORMATS = [
    # Syslog: Oct 14 12:00:00 hostname service: message
    re.compile(
        r'^(?P<timestamp>\w{3}\s+\d{1,2}\s+\d{2}:\d{2}:\d{2})\s+'
        r'(?P<host>\S+)\s+(?P<service>\S+?):\s+(?P<message>.+)$'
    ),
    # Standard: 2024-01-01T12:00:00 [LEVEL] service - message
    re.compile(
        r'^(?P<timestamp>\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})?)\s+'
        r'(?:\[?(?P<level>DEBUG|INFO|WARN(?:ING)?|ERROR|CRITICAL|FATAL)\]?)\s+'
        r'(?:(?P<service>[a-zA-Z0-9_\-\.]+)\s+[-:]\s+)?(?P<message>.+)$',
        re.IGNORECASE
    ),
    # Apache/Nginx: IP - - [date] "method url" status size
    re.compile(
        r'^(?P<host>\S+)\s+-\s+-\s+\[(?P<timestamp>[^\]]+)\]\s+'
        r'"(?P<method>\S+)\s+(?P<url>\S+)[^"]*"\s+(?P<status>\d+)\s+(?P<size>\S+)'
    ),
]


def parse_timestamp(text: str) -> Optional[datetime]:
    """Try to extract and parse a timestamp from a log line."""
    for pattern, fmt in TIMESTAMP_PATTERNS:
        match = re.search(pattern, text)
        if match:
            ts_str = match.group(0)
            # Unix timestamp
            if fmt is None:
                try:
                    ts_val = float(ts_str)
                    if ts_val > 1e10:
                        ts_val /= 1000
                    return datetime.utcfromtimestamp(ts_val)
                except Exception:
                    continue
            # Remove timezone for simple parsing
            ts_clean = re.sub(r'[Z]$', '', ts_str).replace('T', ' ')
            ts_clean = re.sub(r'[+-]\d{2}:\d{2}$', '', ts_clean)
            for f in ['%Y-%m-%d %H:%M:%S.%f', '%Y-%m-%d %H:%M:%S',
                      '%b %d %H:%M:%S', '%d/%b/%Y:%H:%M:%S']:
                try:
                    return datetime.strptime(ts_clean.strip(), f)
                except Exception:
                    continue
    return None


def extract_level(text: str) -> str:
    match = LEVEL_PATTERN.search(text)
    if match:
        raw = match.group(1).upper()
        return LEVEL_MAP.get(raw, 'UNKNOWN')
    if re.search(r'\b(exception|error|fail(?:ed|ure)?)\b', text, re.I):
        return 'ERROR'
    if re.search(r'\b(warn(?:ing)?)\b', text, re.I):
        return 'WARNING'
    return 'UNKNOWN'


def extract_service(text: str) -> Optional[str]:
    match = SERVICE_PATTERN.search(text)
    return match.group(1) if match else None


def extract_host(text: str) -> Optional[str]:
    match = HOST_PATTERN.search(text)
    return match.group(1) if match else None


def extract_trace_id(text: str) -> Optional[str]:
    match = TRACE_PATTERN.search(text)
    return match.group(1) if match else None


def parse_json_log(line: str) -> Optional[Dict[str, Any]]:
    """Try to parse a JSON log line."""
    try:
        data = json.loads(line.strip())
        if isinstance(data, dict):
            return data
    except Exception:
        pass
    return None


def parse_line(line: str, line_number: int, session_id: str) -> Dict[str, Any]:
    """Parse a single log line into a structured record."""
    line = line.strip()
    if not line:
        return None

    result = {
        "session_id": session_id,
        "raw_text": line,
        "line_number": line_number,
        "timestamp": None,
        "level": "UNKNOWN",
        "service": None,
        "host": None,
        "trace_id": None,
        "message": line,
        "extra_fields": {},
        "is_anomaly": False,
        "anomaly_score": 0.0,
    }

    # Try JSON format first
    json_data = parse_json_log(line)
    if json_data:
        result["level"] = LEVEL_MAP.get(
            str(json_data.get("level", json_data.get("severity", "UNKNOWN"))).upper(),
            "UNKNOWN"
        )
        result["service"] = json_data.get("service", json_data.get("app", json_data.get("logger")))
        result["host"] = json_data.get("host", json_data.get("hostname"))
        result["trace_id"] = json_data.get("trace_id", json_data.get("traceId"))
        result["message"] = str(json_data.get("message", json_data.get("msg", line)))

        # Parse timestamp from JSON
        ts_val = json_data.get("timestamp", json_data.get("time", json_data.get("@timestamp")))
        if ts_val:
            if isinstance(ts_val, (int, float)):
                result["timestamp"] = datetime.utcfromtimestamp(ts_val / 1000 if ts_val > 1e10 else ts_val)
            else:
                result["timestamp"] = parse_timestamp(str(ts_val))

        result["extra_fields"] = {
            k: v for k, v in json_data.items()
            if k not in ("level", "severity", "service", "app", "host", "hostname",
                         "trace_id", "traceId", "message", "msg", "timestamp", "time", "@timestamp")
        }
        return result

    # Try structured formats
    for fmt_re in FORMATS:
        match = fmt_re.match(line)
        if match:
            groups = match.groupdict()
            if groups.get("timestamp"):
                result["timestamp"] = parse_timestamp(groups["timestamp"])
            if groups.get("level"):
                result["level"] = LEVEL_MAP.get(groups["level"].upper(), "UNKNOWN")
            result["service"] = groups.get("service")
            result["host"] = groups.get("host")
            result["message"] = groups.get("message", line)
            result["extra_fields"] = {k: v for k, v in groups.items()
                                       if k not in ("timestamp", "level", "service", "host", "message") and v}
            break

    # Fallback: extract fields from raw text
    if result["timestamp"] is None:
        result["timestamp"] = parse_timestamp(line)
    if result["level"] == "UNKNOWN":
        result["level"] = extract_level(line)
    if result["service"] is None:
        result["service"] = extract_service(line)
    if result["host"] is None:
        result["host"] = extract_host(line)
    if result["trace_id"] is None:
        result["trace_id"] = extract_trace_id(line)

    return result


def clean_records(records: List[Dict]) -> List[Dict]:
    """Remove duplicates, normalize fields."""
    seen = set()
    cleaned = []
    for rec in records:
        if rec is None:
            continue
        # Dedup by raw_text
        key = rec["raw_text"]
        if key in seen:
            continue
        seen.add(key)

        # Normalize level
        if rec["level"] not in ("DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"):
            rec["level"] = "UNKNOWN"

        # Normalize message
        rec["message"] = rec["message"].strip()[:4096] if rec["message"] else ""
        cleaned.append(rec)
    return cleaned


def normalize_records(records: List[Dict]) -> pd.DataFrame:
    """Convert cleaned records to a normalized DataFrame."""
    df = pd.DataFrame(records)
    if df.empty:
        return df

    # Fill nulls
    df["service"] = df["service"].fillna("unknown")
    df["host"] = df["host"].fillna("unknown")
    df["trace_id"] = df["trace_id"].fillna("")
    df["message"] = df["message"].fillna("")

    # Sort by timestamp if available
    if "timestamp" in df.columns:
        df = df.sort_values("timestamp", na_position="last").reset_index(drop=True)

    return df


def process_log_text(content: str, session_id: str) -> pd.DataFrame:
    """Full pipeline: raw text → cleaned, normalized DataFrame."""
    lines = content.splitlines()
    logger.info(f"Processing {len(lines)} lines for session {session_id}")

    records = [parse_line(line, i + 1, session_id)
               for i, line in enumerate(lines)]
    records = [r for r in records if r is not None]

    cleaned = clean_records(records)
    df = normalize_records(cleaned)
    logger.info(f"Parsed {len(df)} valid log entries")
    return df
