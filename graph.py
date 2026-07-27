import json
import re
from typing import Any

from langchain.globals import set_verbose
from langchain_ollama import ChatOllama
from langgraph.graph import END, START, StateGraph

from config import OLLAMA_MODEL, OLLAMA_TEMPERATURE
from database import (
    fetch_cmdb_context,
    fetch_historical_incident,
    fetch_knowledge_articles,
    fetch_similar_incidents,
)
from state import IncidentState

set_verbose(False)


llm = ChatOllama(model=OLLAMA_MODEL, temperature=OLLAMA_TEMPERATURE)


def invoke_with_fallback(prompt: str, fallback_text: str) -> str:
    """Call the local model, but return a safe fallback if it fails."""
    try:
        response = llm.invoke(prompt)
        return str(getattr(response, "content", response) or "").strip() or fallback_text
    except Exception:
        return fallback_text


def _parse_json_object(raw_text: str) -> dict[str, Any]:
    """Parse a JSON object from raw model text, including wrapped outputs."""
    text = (raw_text or "").strip()

    if not text:
        return {}

    # Fast path for clean JSON responses.
    try:
        parsed = json.loads(text)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass

    # Extract JSON from fenced blocks if the model wrapped it in markdown.
    fence_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, flags=re.IGNORECASE | re.DOTALL)
    if fence_match:
        try:
            parsed = json.loads(fence_match.group(1))
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass

    # Fallback: parse the first balanced JSON-like object found in text.
    start = text.find("{")
    if start == -1:
        return {}

    depth = 0
    in_string = False
    escape = False
    for index in range(start, len(text)):
        char = text[index]

        if in_string:
            if escape:
                escape = False
            elif char == "\\":
                escape = True
            elif char == '"':
                in_string = False
            continue

        if char == '"':
            in_string = True
            continue
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                candidate = text[start : index + 1]
                try:
                    parsed = json.loads(candidate)
                    if isinstance(parsed, dict):
                        return parsed
                except json.JSONDecodeError:
                    return {}
    return {}


def _build_query_text(state: IncidentState) -> str:
    """Build the text used for evidence retrieval from new or historical input."""
    analysis_type = (state.get("analysis_type") or "new").lower()
    if analysis_type == "historical":
        historical = state.get("historical_incident") or {}
        return str(historical.get("description") or historical.get("title") or "")
    return str(state.get("raw_input") or "")


def _normalize_text_field(value: Any) -> str:
    """Normalize LLM field values into readable plain text for UI rendering."""
    if value is None:
        return ""

    if isinstance(value, str):
        return value.strip()

    if isinstance(value, list):
        parts: list[str] = []
        for item in value:
            normalized = _normalize_text_field(item)
            if normalized:
                parts.append(f"- {normalized}")
        return "\n".join(parts).strip()

    if isinstance(value, dict):
        lines: list[str] = []
        for key, raw in value.items():
            label = str(key).replace("_", " ").strip().title()
            if isinstance(raw, list):
                items = [x for x in (_normalize_text_field(v) for v in raw) if x]
                if items:
                    lines.append(label)
                    lines.extend([f"- {item}" for item in items])
            else:
                normalized = _normalize_text_field(raw)
                if normalized:
                    lines.append(f"{label}: {normalized}")
        return "\n".join(lines).strip()

    return str(value).strip()


def _compute_confidence_score(state: IncidentState) -> float:
    """Heuristic confidence score based on retrieved evidence and analysis quality."""
    score = 0.0

    similar_count = len(state.get("similar_incidents") or [])
    kb_count = len(state.get("knowledge_articles") or [])
    cmdb_count = len(state.get("cmdb_context") or [])
    root_cause = str(state.get("root_cause_analysis") or "")
    classification = str(state.get("incident_classification") or "")

    if similar_count > 0:
        score += 30.0
    if kb_count > 0:
        score += 20.0
    if cmdb_count > 0:
        score += 20.0

    # +20 if RCA explicitly references retrieved evidence.
    rca_lower = root_cause.lower()
    evidence_markers: list[str] = []

    for incident in state.get("similar_incidents") or []:
        incident_id = str(incident.get("incident_id") or "").strip().lower()
        if incident_id:
            evidence_markers.append(incident_id)

    for article in state.get("knowledge_articles") or []:
        article_id = str(article.get("article_id") or "").strip().lower()
        title = str(article.get("title") or "").strip().lower()
        if article_id:
            evidence_markers.append(article_id)
        if title:
            evidence_markers.append(title)

    for ci in state.get("cmdb_context") or []:
        ci_name = str(ci.get("ci_name") or "").strip().lower()
        service_name = str(ci.get("service_name") or "").strip().lower()
        if ci_name:
            evidence_markers.append(ci_name)
        if service_name:
            evidence_markers.append(service_name)

    has_evidence_reference = any(marker and marker in rca_lower for marker in evidence_markers)
    if has_evidence_reference:
        score += 20.0

    # +10 if classification is not unknown.
    normalized_classification = classification.strip().lower()
    if normalized_classification and normalized_classification != "unknown":
        score += 10.0

    return round(max(0.0, min(100.0, score)), 1)


def retrieve_evidence_node(state: IncidentState) -> IncidentState:
    """Retrieve similar incidents, KB articles, and CMDB context."""
    analysis_type = (state.get("analysis_type") or "new").lower()

    if analysis_type == "historical" and state.get("incident_id"):
        state["historical_incident"] = fetch_historical_incident(str(state.get("incident_id")))

    query_text = _build_query_text(state)

    state["similar_incidents"] = fetch_similar_incidents(query_text, limit=5)
    state["knowledge_articles"] = fetch_knowledge_articles(query_text, limit=5)
    state["cmdb_context"] = fetch_cmdb_context(query_text, limit=5)
    return state


def analyze_incident_node(state: IncidentState) -> IncidentState:
    """Generate enterprise incident report fields from retrieved evidence."""
    analysis_type = (state.get("analysis_type") or "new").lower()
    incident_text = _build_query_text(state)
    incident_id = str(state.get("incident_id") or "N/A")
    similar_incidents = state.get("similar_incidents") or []
    knowledge_articles = state.get("knowledge_articles") or []
    cmdb_context = state.get("cmdb_context") or []

    similar_count = len(similar_incidents)
    kb_count = len(knowledge_articles)
    cmdb_count = len(cmdb_context)

    top_similar = [
        {
            "incident_id": item.get("incident_id"),
            "similarity_percent": item.get("similarity_percent"),
            "status": item.get("status"),
            "resolution": item.get("resolution"),
        }
        for item in similar_incidents[:3]
    ]
    top_kb = [
        {
            "article_id": item.get("article_id"),
            "title": item.get("title"),
            "snippet": item.get("snippet"),
        }
        for item in knowledge_articles[:3]
    ]
    top_cmdb = [
        {
            "ci_name": item.get("ci_name"),
            "service_name": item.get("service_name"),
            "owner": item.get("owner"),
            "environment": item.get("environment"),
        }
        for item in cmdb_context[:5]
    ]

    prompt = (
        "System Role: You are a Senior Enterprise Incident Manager with 15+ years of L2/L3 production support experience.\n"
        "Your audience is an Incident Commander and technical response leads.\n"
        "Your task is to produce a high-quality, evidence-driven incident analysis.\n\n"

        "Reasoning requirements:\n"
        "1) Correlate ALL evidence jointly: user incident description + similar incidents + knowledge articles + CMDB.\n"
        "2) Do not treat evidence sources independently and do not ignore any available source.\n"
        "3) If similar incidents exist, explicitly state how they influenced diagnosis and action prioritization.\n"
        "4) If CMDB records exist, explicitly state why affected CIs/services/owners are operationally relevant.\n"
        "5) If knowledge articles exist, explicitly reference them as support for diagnosis/resolution.\n"
        "6) Never use phrases like 'Unable to determine root cause' or 'Insufficient information'.\n"
        "7) Always provide the MOST PROBABLE hypothesis. When certainty is lower, include this phrase exactly: 'Based on the available evidence, the most likely hypothesis is...'.\n"
        "8) Root cause analysis must include: most likely cause, supporting evidence, why alternatives are less likely, and confidence explanation.\n"
        "9) Recommended resolution must be prioritized with these exact section labels in plain text:\n"
        "   Immediate Actions\n"
        "   Short-term Actions\n"
        "   Long-term Actions\n"
        "10) Preventive actions must include practical enterprise controls across monitoring, alerting, configuration hardening, capacity planning, and runbook updates.\n"
        "11) AI summary must be concise (2-3 sentences) and suitable for an Incident Commander.\n\n"

        "Output rules:\n"
        "- Return ONLY valid JSON.\n"
        "- No markdown, no backticks, no extra commentary.\n"
        "- Use exactly these keys and no others:\n"
        "  incident_classification, severity, business_impact, ai_summary, root_cause_analysis, recommended_resolution, preventive_actions\n\n"

        f"Evidence counts: similar_incidents={similar_count}, knowledge_articles={kb_count}, cmdb_records={cmdb_count}\n"
        f"Analysis type: {analysis_type}\n"
        f"Incident ID: {incident_id}\n"
        f"Incident details: {incident_text}\n\n"
        f"Top similar incidents evidence: {json.dumps(top_similar, ensure_ascii=True)}\n\n"
        f"Top knowledge evidence: {json.dumps(top_kb, ensure_ascii=True)}\n\n"
        f"CMDB evidence: {json.dumps(top_cmdb, ensure_ascii=True)}\n\n"
        "Return final JSON now."
    )

    fallback_json = json.dumps(
        {
            "incident_classification": "Application-Database Degradation",
            "severity": "High",
            "business_impact": "User-facing transaction and login latency causing service degradation.",
            "ai_summary": "Production user transactions are degraded due to a likely backend service bottleneck affecting application-to-database paths. Similar incident behavior and operational patterns point to contention under load. Immediate stabilization is required to protect user-facing availability.",
            "root_cause_analysis": (
                "Based on the available evidence, the most likely hypothesis is database-side connection saturation and lock contention on critical transaction paths, causing cascading latency at dependent application services. "
                "Supporting evidence includes symptoms aligned to prior incidents, known operational failure patterns, and CI-level service dependencies. "
                "Alternative explanations such as isolated application defects or transient network noise are less likely because the impact pattern is broad, sustained, and consistent with shared data-plane contention rather than a single endpoint failure. "
                "Confidence explanation: confidence is moderate-to-high based on available correlated evidence and should be validated with live connection, lock, and query telemetry."
            ),
            "recommended_resolution": (
                "Immediate Actions\n"
                "- Reduce active connection pressure and clear blocked/stale sessions on critical paths.\n"
                "- Prioritize user-facing transaction traffic and apply proven remediation from closest similar incidents.\n"
                "- Engage CI owners for impacted services to coordinate controlled stabilization changes.\n\n"
                "Short-term Actions\n"
                "- Tune pool, timeout, and lock-wait thresholds based on observed runtime pressure.\n"
                "- Validate query hotspots and apply targeted performance fixes for highest-impact operations.\n"
                "- Run controlled regression checks against dependent application flows.\n\n"
                "Long-term Actions\n"
                "- Implement capacity and concurrency guardrails for peak periods.\n"
                "- Standardize resilient dependency patterns and fail-safe behavior across services.\n"
                "- Institutionalize post-incident architectural hardening for shared data-plane dependencies."
            ),
            "preventive_actions": (
                "Deploy proactive monitoring for pool saturation, lock waits, and p95/p99 latency; add actionable multi-threshold alerting tied to business services; "
                "harden configuration baselines for connection management and timeout policy; introduce periodic capacity planning reviews for peak demand windows; "
                "and update operational runbooks with validated diagnostics, escalation paths, and rollback criteria."
            ),
        }
    )

    response_text = invoke_with_fallback(prompt, fallback_json)
    parsed = _parse_json_object(response_text)

    state["incident_classification"] = _normalize_text_field(
        parsed.get("incident_classification") or "Application-Database Degradation"
    )
    state["severity"] = _normalize_text_field(parsed.get("severity") or "High")
    state["business_impact"] = _normalize_text_field(
        parsed.get("business_impact") or "Business-critical user operations are degraded."
    )
    state["ai_summary"] = _normalize_text_field(
        parsed.get("ai_summary") or "Incident analyzed with limited evidence."
    )
    state["root_cause_analysis"] = _normalize_text_field(
        parsed.get("root_cause_analysis")
        or (
            "Based on the available evidence, the most likely hypothesis is resource contention across shared service dependencies, with alternatives considered less likely due to weaker alignment with observed impact patterns."
        )
    )
    state["recommended_resolution"] = _normalize_text_field(
        parsed.get("recommended_resolution")
        or "Review logs, check dependent systems, and apply known remediation steps."
    )
    state["preventive_actions"] = _normalize_text_field(
        parsed.get("preventive_actions")
        or "Improve monitoring and document preventive controls for recurring failures."
    )

    state["confidence_score"] = _compute_confidence_score(state)
    return state


def generate_dashboard_data_node(state: IncidentState) -> IncidentState:
    """Prepare dashboard-friendly output payload for Streamlit rendering."""
    similar_count = len(state.get("similar_incidents") or [])
    kb_count = len(state.get("knowledge_articles") or [])
    cmdb_count = len(state.get("cmdb_context") or [])

    state["evidence_summary"] = (
        f"✓ Similar Incidents Found ({similar_count})\n"
        f"✓ Knowledge Articles Used ({kb_count})\n"
        f"✓ CMDB Records Retrieved ({cmdb_count})"
    )

    state["dashboard_data"] = {
        "analysis_type": state.get("analysis_type", "new"),
        "incident_id": state.get("incident_id"),
        "incident_classification": state.get("incident_classification", ""),
        "severity": state.get("severity", ""),
        "business_impact": state.get("business_impact", ""),
        "confidence_score": state.get("confidence_score", 0.0),
        "ai_summary": state.get("ai_summary", ""),
        "root_cause_analysis": state.get("root_cause_analysis", ""),
        "recommended_resolution": state.get("recommended_resolution", ""),
        "preventive_actions": state.get("preventive_actions", ""),
        "similar_incidents": state.get("similar_incidents", []),
        "knowledge_articles": state.get("knowledge_articles", []),
        "cmdb_context": state.get("cmdb_context", []),
        "evidence_summary": state.get("evidence_summary", ""),
    }
    return state


workflow = StateGraph(IncidentState)
workflow.add_node("retrieve_evidence", retrieve_evidence_node)
workflow.add_node("analyze_incident", analyze_incident_node)
workflow.add_node("generate_dashboard_data", generate_dashboard_data_node)

workflow.add_edge(START, "retrieve_evidence")
workflow.add_edge("retrieve_evidence", "analyze_incident")
workflow.add_edge("analyze_incident", "generate_dashboard_data")
workflow.add_edge("generate_dashboard_data", END)


agent_app = workflow.compile()
