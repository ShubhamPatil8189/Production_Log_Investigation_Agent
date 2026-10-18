"""
LangGraph-based RCA Agent.

Graph nodes:
  gather_context → analyze_anomalies → search_history → reason_root_cause → generate_report

State flows through each node, accumulating information for the final RCA report.
"""
from __future__ import annotations

import json
import logging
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
    error: Optional[str]


# ── Node Functions ────────────────────────────────────────────────────────────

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
    state["affected_services"] = list(set(log.get("service", "unknown") for log in anomaly_logs))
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

        response = llm.invoke([SystemMessage(content="You are an expert SRE. Always respond with valid JSON."),
                               HumanMessage(content=prompt)])
        raw = response.content.strip()
        # Strip markdown code blocks if present
        if raw.startswith("```"):
            raw = raw.split("```")[1]
            if raw.startswith("json"):
                raw = raw[4:]

        parsed = json.loads(raw)
        state["root_cause"] = parsed.get("root_cause", "Unable to determine root cause")
        state["confidence"] = float(parsed.get("confidence", 0.5))
        state["recommended_actions"] = parsed.get("recommended_actions", [])
        state["raw_llm_response"] = response.content
        logger.info(f"[Agent] Root cause: {state['root_cause'][:100]}...")
    except Exception as e:
        logger.error(f"[Agent] Root cause reasoning failed: {e}")
        state["root_cause"] = "Unable to determine root cause automatically"
        state["confidence"] = 0.0
        state["recommended_actions"] = ["Review logs manually", "Check service health dashboards"]
        state["error"] = str(e)
    return state


def generate_report(state: AgentState) -> AgentState:
    """Generate the final incident summary."""
    logger.info("[Agent] Generating final report")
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
        "error": None,
    }

    result = await agent.ainvoke(initial_state)
    return result
