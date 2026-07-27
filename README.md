# Incident Analyser AI Agent

AI-powered incident analysis assistant that combines enterprise evidence retrieval with local LLM reasoning.

## Overview

Incident Analyser is a proof-of-concept platform for production support and incident response teams.  
It analyzes either:
- New incident descriptions from operators, or
- Historical incident IDs from a database

Then it generates a structured incident report with:
- Incident classification
- Severity
- Business impact
- AI summary for incident commanders
- Root cause analysis
- Recommended resolution plan
- Preventive actions
- Confidence score

## Why I Built This

Modern support teams lose critical time switching between systems: incident history, CMDB records, and knowledge bases.  
This project demonstrates how an AI workflow can unify these signals into one analysis output to accelerate triage and decision-making.

## Key Features

- Multi-source retrieval from PostgreSQL:
  - Similar incidents
  - Knowledge articles
  - CMDB context
- LangGraph-based workflow orchestration
- Local LLM inference through Ollama (privacy-friendly, no external API required)
- Structured JSON generation with fallback handling
- Confidence scoring based on evidence coverage
- Two interfaces:
  - Streamlit dashboard
  - FastAPI REST endpoint

## Architecture

1. User submits incident input (new text or historical ID)
2. Retrieval layer gathers enterprise evidence from PostgreSQL
3. LangGraph workflow enriches context and constructs prompt
4. Local Ollama model generates structured analysis
5. Output is normalized and returned to API/UI

## Tech Stack

- Python
- LangGraph
- LangChain + langchain-ollama
- FastAPI
- Streamlit
- PostgreSQL (psycopg2)
- Pydantic

## Example Output Fields

- `incident_classification`
- `severity`
- `business_impact`
- `ai_summary`
- `root_cause_analysis`
- `recommended_resolution`
- `preventive_actions`
- `confidence_score`

## What Makes This Interesting

- Uses layered retrieval fallback logic (trigram, full-text, lexical scoring) for resilience
- Works even when certain PostgreSQL extensions are unavailable
- Keeps LLM responses constrained to structured machine-readable output
- Designed for realistic enterprise incident scenarios with synthetic seed data

## Project Structure

- `dashboard.py` — Streamlit interface
- `main.py` — FastAPI endpoint
- `graph.py` — LangGraph workflow logic
- `database.py` — retrieval + ranking strategies
- `state.py` — shared workflow state
- `config.py` — environment-driven configuration
- `scripts/seed_enterprise_data.py` — synthetic enterprise dataset seeding

## Demo Flow

1. Choose analysis mode:
   - Analyze New Incident
   - Analyze Historical Incident
2. Run analysis
3. Review:
   - Severity and classification
   - Evidence-backed root cause
   - Action plan and preventive controls

## Future Improvements

- Add migrations with Alembic
- Add integration test suite for workflow + API
- Add observability (structured logs, metrics, tracing)
- Add authentication/authorization for enterprise deployment

## Author

Built as an AI + backend systems portfolio project focused on incident intelligence, retrieval, and workflow automation.
