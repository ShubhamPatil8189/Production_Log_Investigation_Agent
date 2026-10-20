"""
LangGraph-based RCA Agent.

Graph nodes:
  gather_context → analyze_anomalies → search_history → reason_root_cause → generate_report

State flows through each node, accumulating information for the final RCA report.
"""
from __future__ import annotations

import json
import logging
import math
import re
from collections import Counter
from typing import Any, Dict, List, Optional, TypedDict

from langchain_openai import ChatOpenAI
from langchain_core.messages import HumanMessage, SystemMessage
from langgraph.graph import StateGraph, START, END

logger = logging.getLogger(__name__)

# ── Agent State ───────────────────────────────────────────────────────────────

class AgentState(TypedDict):
    session_id: str
    incident: Dict[str, Any]
    anomaly_logs: List[Dict[str, Any]]
    similar_incidents: List[Dict[str, Any]]
    analysis_notes: str
    root_cause: str
    confidence: float
    affected_services: List[str]
    timeline: List[Dict[str, Any]]
    recommended_actions: List[str]
    summary: str
    raw_llm_response: str
    analysis_method: str
    error: Optional[str]


# ── Node Functions ────────────────────────────────────────────────────────────

_FAILURE_PATTERNS = [
    (
        "database_connectivity",
        re.compile(
            r"connection refused|connection pool (?:is )?exhausted|"
            r"database (?:connection|unavailable|failure)|failed to connect|"
            r"too many database connections|mongodb.{0,30}(?:unavailable|refused)",
            re.IGNORECASE,
        ),
        "Database connectivity or connection-pool exhaustion",
        [
            "Verify database health, network reachability, and connection-pool capacity.",
            "Check database connection limits and inspect recent connection/configuration changes.",
            "Add bounded retries with backoff and alert on pool saturation.",
        ],
    ),
    (
        "memory_pressure",
        re.compile(r"\boom\b|out of memory|memory (?:usage|limit).{0,20}(?:high|exceed|9\d%)|killed process", re.IGNORECASE),
        "Memory pressure or an out-of-memory condition",
        [
            "Inspect memory and container limits for the affected service and host.",
            "Review recent deployments and heap or memory usage around the incident.",
            "Reduce memory pressure and configure alerts before the service reaches its limit.",
        ],
    ),
    (
        "null_reference",
        re.compile(r"nullpointer|nil pointer|null reference|cannot invoke.{0,80}null", re.IGNORECASE),
        "A null reference or missing value in the application code path",
        [
            "Inspect the exception and stack trace at the reported application line.",
            "Validate the missing value before use and add a regression test for this request path.",
            "Check upstream payloads and recent code changes that could produce a null value.",
        ],
    ),
    (
        "certificate",
        re.compile(r"certificate.{0,30}expired|expired.{0,30}certificate|ssl handshake|tls handshake", re.IGNORECASE),
        "An expired certificate or TLS handshake failure",
        [
            "Renew or replace the affected certificate and verify the full certificate chain.",
            "Check certificate deployment and trust-store configuration on affected services.",
            "Add certificate-expiration monitoring and renewal alerts.",
        ],
    ),
    (
        "gateway_timeout",
        re.compile(r"gateway.{0,20}timeout|payment.{0,20}timeout|timed out|timeout after", re.IGNORECASE),
        "A dependency or gateway is timing out",
        [
            "Check the affected dependency's health, latency, and recent error rate.",
            "Review timeout and retry settings to prevent retries from amplifying load.",
            "Use a circuit breaker or queue where appropriate, and alert on sustained latency.",
        ],
    ),
    (
        "redis_connectivity",
        re.compile(r"redis.{0,30}(?:connection lost|unavailable|refused|timeout)", re.IGNORECASE),
        "Redis connectivity loss",
        [
            "Verify Redis health, network connectivity, and available connections.",
            "Review fallback behavior and its impact on the primary database.",
            "Check Redis failover events and add alerts for connection loss.",
        ],
    ),
    (
        "authentication",
        re.compile(r"(?:jwt|token|credential|authentication).{0,40}(?:invalid|failed|expired|mismatch)", re.IGNORECASE),
        "Authentication or token validation failures",
        [
            "Check identity-provider health and token issuer, audience, and signing-key configuration.",
            "Verify clock synchronization and token expiration settings across services.",
            "Review recent authentication configuration changes and failed-request patterns.",
        ],
    ),
    (
        "rate_limiting",
        re.compile(r"rate limit (?:exceeded|reached)|too many requests|throttl(?:e|ed|ing)", re.IGNORECASE),
        "Rate limiting or request throttling",
        [
            "Identify the callers and endpoints exceeding their request limits.",
            "Check whether a traffic spike or retry loop is driving the excess requests.",
            "Tune quotas only after confirming downstream capacity and expected traffic.",
        ],
    ),
]


def _apply_evidence_fallback(state: AgentState) -> None:
    """Create a cautious, actionable hypothesis from this incident's logs."""
    logs = state["anomaly_logs"]
    messages = [
        str(log.get("message", "")).strip()
        for log in logs
        if str(log.get("message", "")).strip()
    ]
    services = state["affected_services"]
    service_text = f" in {', '.join(services[:4])}" if services else ""

    matched_pattern = None
    matched_count = 0
    for _, pattern, _, _ in _FAILURE_PATTERNS:
        matching_logs = [message for message in messages if pattern.search(message)]
        if len(matching_logs) > matched_count:
            matched_pattern = pattern
            matched_count = len(matching_logs)

    if matched_pattern:
        category = next(item for item in _FAILURE_PATTERNS if item[1] is matched_pattern)
        _, _, label, actions = category
        evidence = next(message for message in messages if matched_pattern.search(message))
        state["root_cause"] = (
            f"Likely {label.lower()}{service_text}, indicated by "
            f"{matched_count} anomalous log entr{'y' if matched_count == 1 else 'ies'}. "
            f"This is a log-based hypothesis, not a confirmed cause. Evidence: \"{evidence[:240]}\""
        )
        state["recommended_actions"] = actions
        state["confidence"] = min(
            0.65,
            0.35 + 0.05 * (matched_count - 1)
            + (0.05 if matched_count / max(len(messages), 1) >= 0.5 else 0),
        )
    elif messages:
        most_common_message, count = Counter(messages).most_common(1)[0]
        state["root_cause"] = (
            f"The available logs do not establish a specific failure mechanism{service_text}. "
            f"The most repeated anomalous signal ({count} occurrence{'s' if count != 1 else ''}) is: "
            f"\"{most_common_message[:240]}\". Treat this as a lead for investigation, not a confirmed cause."
        )
        state["recommended_actions"] = [
            "Inspect the full log context around this repeated message and correlate it with nearby errors.",
            "Check health, metrics, and recent changes for the affected service and its dependencies.",
            "Add a targeted alert or diagnostic log to capture the missing failure context.",
        ]
        state["confidence"] = 0.2
    else:
        state["root_cause"] = (
            "There is not enough incident-specific log evidence to identify a root-cause hypothesis."
        )
        state["recommended_actions"] = [
            "Review the incident's source logs and verify that error messages were parsed correctly.",
            "Check affected-service health and dependencies during the incident window.",
        ]
        state["confidence"] = 0.0

    state["analysis_method"] = "heuristic"
    state["summary"] = (
        f"Rule-based analysis reviewed {len(messages)} anomalous log entries affecting "
        f"{', '.join(services) if services else 'unknown services'}. "
        f"{state['root_cause']} Confidence is limited because LLM analysis was unavailable or unusable."
    )


def gather_context(state: AgentState) -> AgentState:
    """Prepare context from incident and anomaly logs."""
    logger.info("[Agent] Gathering context")
    incident = state["incident"]
    anomaly_logs = state["anomaly_logs"]

    # Build a concise timeline from anomaly logs
    timeline = []
    for log in sorted(anomaly_logs, key=lambda x: str(x.get("timestamp", ""))):
        timeline.append({
            "timestamp": str(log.get("timestamp", "unknown")),
            "level": log.get("level", "UNKNOWN"),
            "service": log.get("service", "unknown"),
            "message": log.get("message", "")[:300],
            "anomaly_score": round(float(log.get("anomaly_score", 0)), 3),
        })

    state["timeline"] = timeline
    state["affected_services"] = list(dict.fromkeys(
        log.get("service") or "unknown" for log in anomaly_logs
    ))
    return state


def analyze_anomalies(state: AgentState) -> AgentState:
    """Use LLM to analyze the anomaly patterns."""
    logger.info("[Agent] Analyzing anomalies")
    try:
        llm = _get_llm()
        incident = state["incident"]
        timeline_text = "\n".join(
            f"[{e['timestamp']}] {e['level']} | {e['service']} | score={e['anomaly_score']}: {e['message']}"
            for e in state["timeline"][:30]  # limit context size
        )

        prompt = f"""You are an expert SRE analyzing production log anomalies.

INCIDENT SUMMARY:
- Severity: {incident.get('severity', 'unknown')}
- Services affected: {', '.join(incident.get('services', []))}
- Anomaly count: {incident.get('anomaly_count', 0)}
- Average anomaly score: {incident.get('avg_anomaly_score', 0):.3f}
- Error types: {', '.join(incident.get('error_types', []))}

ANOMALOUS LOG TIMELINE (most anomalous entries):
{timeline_text}

Analyze the patterns you see. What type of failure is this? 
What services are involved? Is there a cascade failure pattern?
Provide a technical analysis in 3-5 sentences."""

        response = llm.invoke([SystemMessage(content="You are an expert SRE and log analyst."),
                               HumanMessage(content=prompt)])
        state["analysis_notes"] = response.content
        logger.info("[Agent] Anomaly analysis complete")
    except Exception as e:
        logger.error(f"[Agent] LLM analysis failed: {e}")
        state["analysis_notes"] = f"Analysis unavailable: {str(e)}"
        state["error"] = str(e)
    return state


def search_history(state: AgentState) -> AgentState:
    """Incorporate similar past incidents into the analysis."""
    logger.info("[Agent] Searching historical incidents")
    similar = state.get("similar_incidents", [])
    if similar:
        history_lines = []
        for s in similar[:3]:
            meta = s.get("metadata", {})
            history_lines.append(
                f"- [similarity={s['similarity']:.2f}] "
                f"Services: {meta.get('services', 'unknown')} | "
                f"Root cause: {meta.get('root_cause', 'unknown')[:200]}"
            )
        state["analysis_notes"] += "\n\nSIMILAR PAST INCIDENTS:\n" + "\n".join(history_lines)
    else:
        state["analysis_notes"] += "\n\nNo similar historical incidents found."
    return state


def reason_root_cause(state: AgentState) -> AgentState:
    """Use LLM to reason about the root cause."""
    logger.info("[Agent] Reasoning about root cause")
    if state.get("error"):
        _apply_evidence_fallback(state)
        return state

    raw_response = ""
    try:
        llm = _get_llm()
        prompt = f"""Based on the following analysis of production log anomalies, determine the root cause.

ANALYSIS:
{state['analysis_notes']}

TASK: Identify the single most likely root cause of this incident.
Respond in JSON format:
{{
  "root_cause": "Clear description of the root cause",
  "confidence": 0.85,
  "recommended_actions": [
    "Immediate action 1",
    "Immediate action 2",
    "Follow-up action 3"
  ]
}}

Only return valid JSON."""

        response = llm.invoke([
            SystemMessage(content="You are an expert SRE. Always respond with valid JSON."),
            HumanMessage(content=prompt),
        ])
        raw_response = response.content if isinstance(response.content, str) else str(response.content)
        object_start = raw_response.find("{")
        if object_start < 0:
            raise ValueError("LLM response did not contain a JSON object")
        parsed, _ = json.JSONDecoder().raw_decode(raw_response[object_start:])
        if not isinstance(parsed, dict):
            raise ValueError("LLM response JSON must be an object")

        root_cause = parsed.get("root_cause")
        actions = parsed.get("recommended_actions")
        confidence = parsed.get("confidence")
        if not isinstance(root_cause, str) or not root_cause.strip():
            raise ValueError("LLM response did not include a root cause")
        if not isinstance(actions, list) or not any(
            isinstance(action, str) and action.strip() for action in actions
        ):
            raise ValueError("LLM response did not include recommended actions")
        if (
            isinstance(confidence, bool)
            or not isinstance(confidence, (int, float))
            or not math.isfinite(confidence)
            or not 0 <= confidence <= 1
        ):
            raise ValueError("LLM response confidence must be between 0 and 1")

        state["root_cause"] = root_cause.strip()
        state["confidence"] = float(confidence)
        state["recommended_actions"] = [
            action.strip() for action in actions
            if isinstance(action, str) and action.strip()
        ]
        state["raw_llm_response"] = raw_response
        state["analysis_method"] = "llm"
        logger.info(f"[Agent] Root cause: {state['root_cause'][:100]}...")
    except Exception as e:
        logger.error(f"[Agent] Root cause reasoning failed: {e}")
        state["error"] = str(e)
        state["raw_llm_response"] = raw_response
        _apply_evidence_fallback(state)
    return state


def generate_report(state: AgentState) -> AgentState:
    """Generate the final incident summary."""
    logger.info("[Agent] Generating final report")
    if state["analysis_method"] == "heuristic":
        return state
    try:
        llm = _get_llm()
        prompt = f"""Write a concise executive summary (3-4 sentences) for this production incident report.

Root Cause: {state['root_cause']}
Affected Services: {', '.join(state['affected_services'])}
Severity: {state['incident'].get('severity', 'unknown')}
Confidence: {state['confidence']:.0%}
Analysis: {state['analysis_notes'][:500]}

Write a clear, professional summary suitable for an engineering incident report."""

        response = llm.invoke([HumanMessage(content=prompt)])
        state["summary"] = response.content
    except Exception as e:
        logger.error(f"[Agent] Report generation failed: {e}")
        state["summary"] = (
            f"Automated analysis detected {state['incident'].get('anomaly_count', 0)} anomalies "
            f"affecting services: {', '.join(state['affected_services'])}. "
            f"Root cause: {state['root_cause']}. "
            f"Confidence: {state['confidence']:.0%}."
        )
    return state


# ── LLM Factory ───────────────────────────────────────────────────────────────

def _get_llm():
    from config import settings

    if settings.llm_provider == "ollama":
        # Ollama exposes an OpenAI-compatible REST API — no real key needed.
        return ChatOpenAI(
            model=settings.llm_model,
            base_url=f"{settings.ollama_base_url.rstrip('/')}/v1",
            api_key="ollama",          # required by the client but ignored by Ollama
            temperature=0.1,
            timeout=120,               # local models can be slower
        )

    # Default: OpenAI
    return ChatOpenAI(
        model=settings.llm_model,
        api_key=settings.openai_api_key,
        temperature=0.1,
        timeout=60,
    )


# ── Graph Builder ─────────────────────────────────────────────────────────────

def build_agent():
    graph = StateGraph(AgentState)

    graph.add_node("gather_context", gather_context)
    graph.add_node("analyze_anomalies", analyze_anomalies)
    graph.add_node("search_history", search_history)
    graph.add_node("reason_root_cause", reason_root_cause)
    graph.add_node("generate_report", generate_report)

    graph.add_edge(START, "gather_context")
    graph.add_edge("gather_context", "analyze_anomalies")
    graph.add_edge("analyze_anomalies", "search_history")
    graph.add_edge("search_history", "reason_root_cause")
    graph.add_edge("reason_root_cause", "generate_report")
    graph.add_edge("generate_report", END)

    return graph.compile()


# ── Public API ────────────────────────────────────────────────────────────────

async def run_rca_agent(
    session_id: str,
    incident: Dict[str, Any],
    anomaly_logs: List[Dict[str, Any]],
    similar_incidents: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Run the LangGraph RCA agent and return the final report data."""
    agent = build_agent()

    initial_state: AgentState = {
        "session_id": session_id,
        "incident": incident,
        "anomaly_logs": anomaly_logs,
        "similar_incidents": similar_incidents,
        "analysis_notes": "",
        "root_cause": "",
        "confidence": 0.0,
        "affected_services": [],
        "timeline": [],
        "recommended_actions": [],
        "summary": "",
        "raw_llm_response": "",
        "analysis_method": "llm",
        "error": None,
    }

    result = await agent.ainvoke(initial_state)
    return result
