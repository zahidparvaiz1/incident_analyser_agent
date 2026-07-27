from typing import Any, TypedDict


class IncidentState(TypedDict, total=False):
    """Shared memory for the incident-analysis agent.

    Each field stores one piece of information the agent can read and update
    as it moves through the analysis workflow.
    """

    # Input mode and request data
    analysis_type: str
    incident_id: str
    raw_input: str

    # Historical incident context (when analysis_type is historical)
    historical_incident: dict[str, Any]

    # Retrieved evidence
    similar_incidents: list[dict[str, Any]]
    knowledge_articles: list[dict[str, Any]]
    cmdb_context: list[dict[str, Any]]

    # AI-generated analysis outputs
    incident_classification: str
    severity: str
    business_impact: str
    ai_summary: str
    root_cause_analysis: str
    recommended_resolution: str
    preventive_actions: str

    # Final reporting fields
    evidence_summary: str
    confidence_score: float
    dashboard_data: dict[str, Any]
