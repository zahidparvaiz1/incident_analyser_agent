from fastapi import FastAPI
from pydantic import BaseModel

from graph import agent_app


app = FastAPI(title="Incident Agent Prototype")


class IncidentRequest(BaseModel):
    analysis_type: str = "new"
    incident_id: str | None = None
    incident_description: str | None = None


class IncidentResponse(BaseModel):
    status: str
    analysis_type: str
    incident_id: str | None = None
    incident_classification: str | None = None
    severity: str | None = None
    business_impact: str | None = None
    ai_summary: str | None = None
    root_cause_analysis: str | None = None
    recommended_resolution: str | None = None
    preventive_actions: str | None = None
    similar_incidents: list[dict] = []
    knowledge_articles: list[dict] = []
    cmdb_context: list[dict] = []
    evidence_summary: str | None = None
    confidence_score: float | None = None
    dashboard_data: dict | None = None


@app.post("/api/v1/incident", response_model=IncidentResponse)
async def analyze_incident(request: IncidentRequest) -> IncidentResponse:
    """Analyze a new or historical incident with the LangGraph PoC workflow."""
    payload = {
        "analysis_type": request.analysis_type,
        "incident_id": request.incident_id,
        "raw_input": request.incident_description,
    }
    result = await agent_app.ainvoke(payload)

    return IncidentResponse(
        status="success",
        analysis_type=str(result.get("analysis_type") or request.analysis_type),
        incident_id=result.get("incident_id"),
        incident_classification=result.get("incident_classification"),
        severity=result.get("severity"),
        business_impact=result.get("business_impact"),
        ai_summary=result.get("ai_summary"),
        root_cause_analysis=result.get("root_cause_analysis"),
        recommended_resolution=result.get("recommended_resolution"),
        preventive_actions=result.get("preventive_actions"),
        similar_incidents=result.get("similar_incidents") or [],
        knowledge_articles=result.get("knowledge_articles") or [],
        cmdb_context=result.get("cmdb_context") or [],
        evidence_summary=result.get("evidence_summary"),
        confidence_score=result.get("confidence_score"),
        dashboard_data=result.get("dashboard_data"),
    )
