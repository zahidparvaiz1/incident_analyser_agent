import os
import asyncio
from typing import Any

import psycopg2
import streamlit as st

from config import DB_HOST, DB_NAME, DB_PASSWORD, DB_PORT, DB_USER
from graph import agent_app


def _get_connection():
    return psycopg2.connect(
        host=DB_HOST,
        port=DB_PORT,
        database=DB_NAME,
        user=DB_USER,
        password=DB_PASSWORD,
    )


def fetch_incident_options(limit: int = 200) -> list[dict[str, str]]:
    """Load historical incidents for dropdown selection."""
    try:
        connection = _get_connection()
        cursor = connection.cursor()
        cursor.execute(
            """
            SELECT incident_id, COALESCE(title, '') AS title
            FROM incidents
            WHERE incident_id IS NOT NULL
            ORDER BY incident_id DESC
            LIMIT %s;
            """,
            (limit,),
        )
        rows = cursor.fetchall() or []
        cursor.close()
        connection.close()

        options: list[dict[str, str]] = []
        for incident_id, title in rows:
            label = f"{incident_id} - {title}" if title else str(incident_id)
            options.append({"incident_id": str(incident_id), "label": label})
        return options
    except Exception:
        return []


def run_analysis(payload: dict[str, Any]) -> dict[str, Any]:
    """Run the LangGraph workflow directly in-process (no HTTP API calls)."""
    try:
        result = asyncio.run(agent_app.ainvoke(payload))
    except RuntimeError:
        loop = asyncio.new_event_loop()
        try:
            asyncio.set_event_loop(loop)
            result = loop.run_until_complete(agent_app.ainvoke(payload))
        finally:
            loop.close()
            asyncio.set_event_loop(None)
    return dict(result)


def render_similar_incidents(items: list[dict[str, Any]]) -> None:
    if not items:
        st.info("No similar incidents found.")
        return

    normalized = []
    for item in items:
        normalized.append(
            {
                "Incident ID": item.get("incident_id", ""),
                "Similarity %": item.get("similarity_percent", ""),
                "Resolution": item.get("resolution", ""),
                "Status": item.get("status", ""),
            }
        )
    st.dataframe(normalized, use_container_width=True)


def render_knowledge_articles(items: list[dict[str, Any]]) -> None:
    if not items:
        st.info("No knowledge articles found.")
        return

    for item in items:
        title = str(item.get("title") or "Untitled")
        snippet = str(item.get("snippet") or "")
        st.markdown(f"**{title}**")
        st.write(snippet)
        st.divider()


def render_cmdb_context(items: list[dict[str, Any]]) -> None:
    if not items:
        st.info("No CMDB context found.")
        return

    normalized = []
    for item in items:
        normalized.append(
            {
                "CI": item.get("ci_name", ""),
                "Service": item.get("service_name", ""),
                "Owner": item.get("owner", ""),
                "Environment": item.get("environment", ""),
            }
        )
    st.dataframe(normalized, use_container_width=True)


def _confidence_color(confidence: float) -> str:
    """Pick a simple color by confidence band for visual clarity."""
    if confidence >= 75:
        return "#22c55e"
    if confidence >= 50:
        return "#eab308"
    return "#ef4444"


def _normalize_severity_label(value: Any) -> str:
    """Render severity as text labels only (Critical/High/Medium/Low)."""
    text = str(value or "").strip()
    if not text:
        return ""

    numeric_map = {
        "1": "Critical",
        "2": "High",
        "3": "Medium",
        "4": "Low",
    }
    if text in numeric_map:
        return numeric_map[text]

    lowered = text.lower()
    if lowered in {"critical", "high", "medium", "low"}:
        return lowered.capitalize()

    # Handle common formats like sev1, p1, severity 2, etc.
    if any(token in lowered for token in ["sev1", "p1", "critical"]):
        return "Critical"
    if any(token in lowered for token in ["sev2", "p2", "high"]):
        return "High"
    if any(token in lowered for token in ["sev3", "p3", "medium"]):
        return "Medium"
    if any(token in lowered for token in ["sev4", "p4", "low"]):
        return "Low"

    return text


def render_results(result: dict[str, Any]) -> None:
    dashboard_data = result.get("dashboard_data") or {}

    severity = result.get("severity") or dashboard_data.get("severity") or ""
    severity = _normalize_severity_label(severity)
    incident_classification = (
        result.get("incident_classification")
        or dashboard_data.get("incident_classification")
        or ""
    )
    business_impact = result.get("business_impact") or dashboard_data.get("business_impact") or ""

    ai_summary = result.get("ai_summary") or dashboard_data.get("ai_summary") or ""
    root_cause_analysis = result.get("root_cause_analysis") or dashboard_data.get("root_cause_analysis") or ""
    recommended_resolution = (
        result.get("recommended_resolution") or dashboard_data.get("recommended_resolution") or ""
    )
    preventive_actions = result.get("preventive_actions") or dashboard_data.get("preventive_actions") or ""

    similar_incidents = result.get("similar_incidents") or dashboard_data.get("similar_incidents") or []
    knowledge_articles = result.get("knowledge_articles") or dashboard_data.get("knowledge_articles") or []
    cmdb_context = result.get("cmdb_context") or dashboard_data.get("cmdb_context") or []
    evidence_summary = result.get("evidence_summary") or dashboard_data.get("evidence_summary") or ""

    confidence = result.get("confidence_score")
    if confidence is None:
        confidence = dashboard_data.get("confidence_score")

    st.success("Analysis completed.")

    st.subheader("Severity")
    st.write(severity)

    st.subheader("Incident Classification")
    st.write(incident_classification)

    st.subheader("AI Summary")
    st.write(ai_summary)

    st.subheader("Business Impact")
    st.write(business_impact)

    st.subheader("Root Cause Analysis")
    st.write(root_cause_analysis)

    st.subheader("Recommended Resolution")
    st.write(recommended_resolution)

    st.subheader("Preventive Actions")
    st.write(preventive_actions)

    with st.expander("Similar Incidents", expanded=False):
        render_similar_incidents(similar_incidents)

    with st.expander("Knowledge Articles", expanded=False):
        render_knowledge_articles(knowledge_articles)

    with st.expander("CMDB Context", expanded=False):
        render_cmdb_context(cmdb_context)

    with st.expander("Evidence Summary", expanded=True):
        st.markdown(evidence_summary)

    st.subheader("Confidence Score")
    if confidence is None:
        st.write("N/A")
    else:
        confidence_value = float(confidence)
        normalized = max(0.0, min(100.0, confidence_value))
        color = _confidence_color(normalized)
        st.metric("Confidence", f"{normalized}%")
        st.markdown(
            (
                '<div style="width:100%;background:#e5e7eb;border-radius:999px;height:14px;">'
                f'<div style="width:{normalized}%;background:{color};height:14px;border-radius:999px;"></div>'
                "</div>"
            ),
            unsafe_allow_html=True,
        )


def main() -> None:
    st.set_page_config(page_title="Incident Analyser AI Agent", layout="wide")

    st.title("Incident Analyser AI Agent")
    st.caption("Proof-of-Concept dashboard with fully local Ollama-powered analysis")

    analysis_choice = st.selectbox(
        "Select Analysis Type",
        ["Analyze New Incident", "Analyze Historical Incident"],
    )

    incident_id: str | None = None
    incident_description: str | None = None

    if analysis_choice == "Analyze Historical Incident":
        options = fetch_incident_options()
        if options:
            selected_label = st.selectbox(
                "Select Incident from dropdown",
                [item["label"] for item in options],
            )
            selected = next((item for item in options if item["label"] == selected_label), None)
            incident_id = selected["incident_id"] if selected else None
        else:
            st.warning("No incidents available in database for dropdown selection.")
            incident_id = st.text_input("Enter Incident ID") or None
    else:
        incident_description = st.text_area(
            "Enter Incident Description",
            height=140,
            placeholder="Describe the incident symptoms, impacted service, and observed errors.",
        )

    if st.button("Run Analysis", type="primary"):
        try:
            if analysis_choice == "Analyze Historical Incident":
                if not incident_id:
                    st.error("Please select a historical incident.")
                    return
                payload = {
                    "analysis_type": "historical",
                    "incident_id": incident_id,
                    "raw_input": None,
                }
            else:
                if not incident_description or not incident_description.strip():
                    st.error("Please enter an incident description.")
                    return
                payload = {
                    "analysis_type": "new",
                    "incident_id": None,
                    "raw_input": incident_description.strip(),
                }

            with st.spinner("Running incident analysis..."):
                result = run_analysis(payload)
            render_results(result)
        except Exception as exc:
            st.error(f"Unexpected error: {exc}")


if __name__ == "__main__":
    main()
