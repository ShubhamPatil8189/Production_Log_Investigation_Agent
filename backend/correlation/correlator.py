import pandas as pd
import numpy as np
from sklearn.cluster import DBSCAN
from typing import List, Dict, Any, Optional
from datetime import timedelta
import logging

logger = logging.getLogger(__name__)


def _severity_score(level: str) -> int:
    return {"DEBUG": 0, "INFO": 1, "UNKNOWN": 1, "WARNING": 2, "ERROR": 3, "CRITICAL": 4}.get(level, 1)


def _classify_severity(df_group: pd.DataFrame) -> str:
    max_level = df_group["level"].map(_severity_score).max()
    if max_level >= 4:
        return "critical"
    if max_level >= 3:
        return "high"
    if max_level >= 2:
        return "medium"
    return "low"


def correlate_by_time_window(
    df: pd.DataFrame,
    window_seconds: int = 60,
    min_anomalies: int = 2
) -> List[Dict[str, Any]]:
    """
    Group anomalous log entries that fall within `window_seconds` of each other.
    Returns a list of incident group dicts.
    """
    anomaly_df = df[df["is_anomaly"] == True].copy()
    if anomaly_df.empty:
        logger.info("No anomalies to correlate")
        return []

    # Sort by timestamp, fallback to line_number
    if "timestamp" in anomaly_df.columns and anomaly_df["timestamp"].notna().sum() > 0:
        anomaly_df = anomaly_df.sort_values("timestamp", na_position="last")
        use_time = True
    else:
        anomaly_df = anomaly_df.sort_values("line_number")
        use_time = False

    groups = []
    current_group = []
    current_end = None

    for _, row in anomaly_df.iterrows():
        if use_time and row["timestamp"] is not None:
            event_time = pd.Timestamp(row["timestamp"])
            if current_end is None or event_time <= current_end:
                current_group.append(row)
                if current_end is None:
                    current_end = event_time + timedelta(seconds=window_seconds)
                else:
                    current_end = max(current_end, event_time + timedelta(seconds=window_seconds))
            else:
                if len(current_group) >= min_anomalies:
                    groups.append(current_group)
                current_group = [row]
                current_end = event_time + timedelta(seconds=window_seconds)
        else:
            # Line-number fallback: group every N consecutive anomalies
            current_group.append(row)
            if len(current_group) >= 10:
                groups.append(current_group)
                current_group = []

    if current_group and len(current_group) >= min_anomalies:
        groups.append(current_group)

    incident_groups = []
    for i, group_rows in enumerate(groups):
        group_df = pd.DataFrame(group_rows)
        services = list(group_df["service"].dropna().unique())
        error_types = list(group_df["level"].unique())
        start_time = group_df["timestamp"].min() if "timestamp" in group_df else None
        end_time = group_df["timestamp"].max() if "timestamp" in group_df else None

        incident_groups.append({
            "group_index": i,
            "anomaly_indices": [int(index) for index in group_df.index],
            "anomaly_count": len(group_df),
            "services": services,
            "start_time": start_time,
            "end_time": end_time,
            "severity": _classify_severity(group_df),
            "error_types": error_types,
            "log_ids": list(group_df.get("_id", group_df.index.astype(str))),
            "representative_messages": group_df.nlargest(3, "anomaly_score")["message"].tolist(),
            "avg_anomaly_score": float(group_df["anomaly_score"].mean()),
        })

    logger.info(f"Time-window correlation: {len(incident_groups)} incident groups")
    return incident_groups


def correlate_by_embeddings(
    df: pd.DataFrame,
    embeddings: np.ndarray,
    eps: float = 0.3,
    min_samples: int = 2
) -> List[Dict[str, Any]]:
    """
    DBSCAN clustering on anomaly embeddings for semantic grouping.
    Returns cluster assignments.
    """
    anomaly_mask = df["is_anomaly"] == True
    if anomaly_mask.sum() < min_samples:
        return []

    anomaly_embeddings = embeddings[anomaly_mask]
    # Use cosine distance (1 - cosine_sim since embeddings are normalized)
    clustering = DBSCAN(eps=eps, min_samples=min_samples, metric="cosine", n_jobs=-1)
    labels = clustering.fit_predict(anomaly_embeddings)

    cluster_groups = []
    unique_labels = set(labels) - {-1}
    for cluster_id in unique_labels:
        cluster_mask = labels == cluster_id
        cluster_df = df[anomaly_mask].iloc[cluster_mask]
        cluster_groups.append({
            "cluster_id": int(cluster_id),
            "size": int(cluster_mask.sum()),
            "services": list(cluster_df["service"].dropna().unique()),
            "representative": cluster_df.nlargest(1, "anomaly_score")["message"].iloc[0] if not cluster_df.empty else "",
            "indices": list(cluster_df.index),
        })

    logger.info(f"Embedding correlation: {len(cluster_groups)} semantic clusters")
    return cluster_groups


def merge_correlations(
    time_groups: List[Dict],
    semantic_clusters: List[Dict],
    session_id: str
) -> List[Dict[str, Any]]:
    """Merge time-based and semantic correlations into final incident groups."""
    incidents = []

    # Use time groups as primary, enrich with cluster info
    for tg in time_groups:
        incident = {
            "session_id": session_id,
            "anomaly_indices": tg.get("anomaly_indices", []),
            "anomaly_count": tg["anomaly_count"],
            "services": tg["services"],
            "start_time": tg.get("start_time"),
            "end_time": tg.get("end_time"),
            "severity": tg["severity"],
            "error_types": tg["error_types"],
            "representative_messages": tg["representative_messages"],
            "avg_anomaly_score": tg["avg_anomaly_score"],
            "similar_past_incidents": [],
        }
        incidents.append(incident)

    # If no time groups, use semantic clusters
    if not incidents and semantic_clusters:
        for sc in semantic_clusters:
            incidents.append({
                "session_id": session_id,
                "anomaly_indices": sc["indices"],
                "anomaly_count": sc["size"],
                "services": sc["services"],
                "start_time": None,
                "end_time": None,
                "severity": "medium",
                "error_types": [],
                "representative_messages": [sc["representative"]],
                "avg_anomaly_score": 0.0,
                "similar_past_incidents": [],
            })

    return incidents
