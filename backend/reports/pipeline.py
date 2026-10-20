"""
Orchestrates the full analysis pipeline:
  parse → anomaly_detect → embed → correlate → vector_search → agent → store
"""
import asyncio
import logging
import uuid
from datetime import datetime
from typing import Dict, Any, List

import numpy as np
import pandas as pd

from processing.parser import process_log_text
from ml.anomaly import detect_anomalies
from ml.embeddings import embed_dataframe
from correlation.correlator import correlate_by_time_window, correlate_by_embeddings, merge_correlations
from vector_store.faiss_store import (
    search_similar_incidents, add_incident_to_store, add_log_embeddings_batch
)
from agent.rca_agent import run_rca_agent
from config import settings

logger = logging.getLogger(__name__)


async def run_full_analysis(
    content: str,
    session_id: str,
    db,
    ws_callback=None  # optional async callable for real-time progress
) -> Dict[str, Any]:
    """
    Full pipeline runner. ws_callback(message: str) sends progress updates.
    """
    async def progress(msg: str):
        logger.info(msg)
        if ws_callback:
            await ws_callback(msg)

    # ── 1. Parse ────────────────────────────────────────────────────────────
    await progress("⚙️ Parsing log entries...")
    df = await asyncio.get_event_loop().run_in_executor(
        None, process_log_text, content, session_id
    )
    if df.empty:
        raise ValueError("No valid log entries found in the uploaded content")

    # ── 2. Anomaly Detection ──────────────────────────────────────────────
    await progress(f"🔍 Detecting anomalies in {len(df)} log entries...")
    df, scores = await asyncio.get_event_loop().run_in_executor(
        None, detect_anomalies, df, settings.anomaly_contamination
    )
    anomaly_count = int(df["is_anomaly"].sum())
    await progress(f"🚨 Found {anomaly_count} anomalies ({anomaly_count/len(df)*100:.1f}%)")

    # ── 3. Embed ──────────────────────────────────────────────────────────
    await progress("🧠 Computing semantic embeddings (MiniLM)...")
    df, embeddings = await asyncio.get_event_loop().run_in_executor(
        None, embed_dataframe, df, "message", settings.embedding_model
    )

    # ── 4. Store logs in MongoDB ──────────────────────────────────────────
    await progress("💾 Storing log entries in MongoDB...")
    log_records = df.to_dict(orient="records")
    # Convert numpy/pandas types for BSON
    for rec in log_records:
        for k, v in rec.items():
            if isinstance(v, (np.integer,)):
                rec[k] = int(v)
            elif isinstance(v, (np.floating,)):
                rec[k] = float(v)
            elif isinstance(v, (np.bool_,)):
                rec[k] = bool(v)
            elif pd.isna(v) if not isinstance(v, (list, dict)) else False:
                rec[k] = None
        rec["session_id"] = session_id

    if log_records:
        result = await db.logs.insert_many(log_records)
        log_ids = [str(oid) for oid in result.inserted_ids]
    else:
        log_ids = []

    # ── 5. Store anomaly embeddings in vector store ───────────────────────
    if len(log_ids) > 0 and len(embeddings) > 0:
        try:
            valid_len = min(len(log_ids), len(embeddings))
            valid_embs = embeddings[:valid_len]
            meta_list = [
                {"session_id": session_id, "level": str(log_records[i].get("level", "")),
                 "service": str(log_records[i].get("service", ""))}
                for i in range(valid_len)
            ]
            await asyncio.get_event_loop().run_in_executor(
                None, add_log_embeddings_batch,
                log_ids[:valid_len], valid_embs, meta_list,
                settings.faiss_persist_dir
            )
        except Exception as e:
            logger.warning(f"Log embedding storage failed (non-critical): {e}")

    # ── 6. Correlate events ───────────────────────────────────────────────
    await progress("🔗 Correlating anomalous events...")
    time_groups = correlate_by_time_window(df, settings.correlation_window_seconds)
    if len(embeddings) > 0:
        semantic_clusters = correlate_by_embeddings(df, embeddings)
    else:
        semantic_clusters = []

    incidents = merge_correlations(time_groups, semantic_clusters, session_id)
    await progress(f"📦 Identified {len(incidents)} incident groups")

    if not incidents:
        # Fallback: treat all anomalies as one incident
        anomaly_df = df[df["is_anomaly"] == True]
        if not anomaly_df.empty:
            incidents = [{
                "session_id": session_id,
                "anomaly_indices": [int(index) for index in anomaly_df.index],
                "anomaly_count": len(anomaly_df),
                "services": list(anomaly_df["service"].dropna().unique()),
                "start_time": anomaly_df["timestamp"].min() if "timestamp" in anomaly_df else None,
                "end_time": anomaly_df["timestamp"].max() if "timestamp" in anomaly_df else None,
                "severity": "medium",
                "error_types": list(anomaly_df["level"].unique()),
                "representative_messages": anomaly_df.nlargest(3, "anomaly_score")["message"].tolist(),
                "avg_anomaly_score": float(anomaly_df["anomaly_score"].mean()),
                "similar_past_incidents": [],
            }]

    # ── 7. Run agent for each incident ────────────────────────────────────
    reports = []
    for i, incident in enumerate(incidents[:5]):  # max 5 incidents per session
        await progress(f"🤖 Running LangGraph agent for incident {i+1}/{min(len(incidents), 5)}...")

        anomaly_indices = incident.get("anomaly_indices", [])
        if anomaly_indices:
            incident_anomalies = df.loc[anomaly_indices]
        else:
            incident_anomalies = df[df["is_anomaly"] == True]

        # Incident embedding = mean of anomaly embeddings
        incident_embedding = None
        if len(embeddings) > 0 and not incident_anomalies.empty:
            anom_idx = incident_anomalies.index.tolist()
            valid_idx = [idx for idx in anom_idx if 0 <= idx < len(embeddings)]
            if valid_idx:
                incident_embedding = embeddings[valid_idx].mean(axis=0)

        # Search for similar past incidents
        similar = []
        if incident_embedding is not None:
            try:
                similar = await asyncio.get_event_loop().run_in_executor(
                    None, search_similar_incidents,
                    incident_embedding, 5, settings.faiss_persist_dir
                )
            except Exception as e:
                logger.warning(f"Vector search failed: {e}")

        incident["similar_past_incidents"] = similar

        # Get anomaly log details
        anomaly_logs = incident_anomalies.head(50).to_dict(orient="records")
        for rec in anomaly_logs:
            for k, v in rec.items():
                if isinstance(v, (np.integer,)):
                    rec[k] = int(v)
                elif isinstance(v, (np.floating,)):
                    rec[k] = float(v)
                elif isinstance(v, (np.bool_,)):
                    rec[k] = bool(v)

        # Run LangGraph agent
        try:
            agent_result = await run_rca_agent(
                session_id=session_id,
                incident=incident,
                anomaly_logs=anomaly_logs,
                similar_incidents=similar,
            )
        except Exception as e:
            logger.error(f"Agent failed for incident {i}: {e}")
            agent_result = {
                "summary": f"Automated analysis: {incident['anomaly_count']} anomalies in {', '.join(incident['services'])}",
                "root_cause": "Agent error — manual review required",
                "confidence": 0.0,
                "analysis_method": "heuristic",
                "affected_services": incident["services"],
                "timeline": [],
                "recommended_actions": ["Review logs manually"],
                "raw_llm_response": str(e),
            }

        # Save incident to MongoDB
        incident_doc = {
            **{key: value for key, value in incident.items() if key != "anomaly_indices"},
            "start_time": str(incident.get("start_time")) if incident.get("start_time") else None,
            "end_time": str(incident.get("end_time")) if incident.get("end_time") else None,
            "created_at": datetime.utcnow(),
        }
        inc_result = await db.incidents.insert_one(incident_doc)
        incident_id = str(inc_result.inserted_id)

        # Save RCA report
        report_doc = {
            "session_id": session_id,
            "incident_id": incident_id,
            "summary": agent_result.get("summary", ""),
            "root_cause": agent_result.get("root_cause", ""),
            "confidence": agent_result.get("confidence", 0.0),
            "analysis_method": agent_result.get("analysis_method", "llm"),
            "affected_services": agent_result.get("affected_services", []),
            "timeline": agent_result.get("timeline", [])[:20],
            "recommended_actions": agent_result.get("recommended_actions", []),
            "similar_incidents": similar,
            "raw_llm_response": agent_result.get("raw_llm_response", ""),
            "created_at": datetime.utcnow(),
        }
        rep_result = await db.reports.insert_one(report_doc)
        report_doc["id"] = str(rep_result.inserted_id)
        reports.append(report_doc)

        # Store incident embedding in vector store for future search
        if incident_embedding is not None:
            try:
                await asyncio.get_event_loop().run_in_executor(
                    None, add_incident_to_store,
                    incident_id,
                    incident_embedding,
                    {
                        "session_id": session_id,
                        "severity": incident.get("severity", ""),
                        "services": str(incident.get("services", [])),
                        "root_cause": agent_result.get("root_cause", "")[:200],
                    },
                    settings.faiss_persist_dir
                )
            except Exception as e:
                logger.warning(f"Incident vector storage failed: {e}")

    await progress("✅ Analysis complete!")
    return {
        "session_id": session_id,
        "total_logs": len(df),
        "anomaly_count": anomaly_count,
        "incident_count": len(incidents),
        "report_count": len(reports),
        "reports": reports,
    }
