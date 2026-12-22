# LeadFlow AI — Autonomous Multi-Agent B2B Lead Research & Outreach Pipeline

An executive-ready **autonomous multi-agent workflow** built with **LangGraph**, **FastAPI**, **SQLite**, and **React + Vite** where:

- **Agent 1 (`scraper_agent`)** scrapes inbound lead URLs & form payloads to extract normalized firmographic signals and pain points.
- **Agent 2 (`research_agent`)** researches the company profile via **Web Search APIs** (Tavily, Serper, or DuckDuckGo + resilient fallback) and computes a transparent **4-pillar ICP Fit Score (0–100)**.
- **Agent 3 (`outreach_agent`)** drafts hyper-personalized outreach emails tailored to the company research and pushes them directly into **HubSpot** and **Slack**.

Built specifically to demonstrate production-grade AI workflow automation for **founders and operations managers** looking to eliminate expensive manual RevOps/SDR workflows.

## Key Architecture Highlights

- **State Management & Cyclic Routing in LangGraph**: Uses a typed `PipelineState` `StateGraph` compiled with `MemorySaver` checkpointing (`thread_id = run_id`) and conditional routers:
  - **Low-Confidence Cyclic Re-Search**: If Agent 2's `research_confidence < 0.65`, LangGraph cyclically routes back to `research_agent` with a broadened search query.
  - **Quality Gate Critic Loop**: `quality_check` audits Agent 3's email for company-specific research hooks, brevity, and zero spam clichés; drafts scoring `< 75` inject feedback into state and cyclically route back to `outreach_agent` for an automatic rewrite.
  - **Disqualification Short-Circuit**: Leads scoring below `min_icp_score` bypass Agent 3 automatically to save tokens and keep CRM pipelines clean.
- **Error-Handling Node with Automatic Self-Correction Loops (`error_handler`)**: Catches upstream HTTP/scrape timeouts or transient errors, switches execution strategy (e.g., `scrape_fallback_mode=True`), increments retry telemetry, and cyclically retries the failed agent without crashing.
- **Seamless Third-Party Webhook Integrations**:
  - **Outbound**: HubSpot CRM Contacts API / Webhook, Slack rich **Block Kit** alerts, and HMAC-SHA256 signed custom webhooks (`X-LeadFlow-Signature`) for n8n, Zapier, or Make — with live delivery logs and sandbox payload inspection.
  - **Inbound**: `POST /api/webhooks/inbound` triggers the full multi-agent pipeline from Typeform, Webflow, HubSpot Forms, or Zapier.
- **Interactive Fault-Injection Simulator & € ROI Calculator**: Built-in demo presets let prospective clients test all three cyclic self-correction loops live and calculate payback period in days.

```mermaid
flowchart LR
    START((Inbound Lead)) --> A1[Agent 1: Scraper]
    A1 -->|Success| A2[Agent 2: Web Research & ICP Scorer]
    A1 -->|Fault| EH[Error Handler & Self-Corrector]
    EH -->|Auto-Recover Retry| A1
    A2 -->|Confidence < 65%| A2
    A2 -->|Disqualified| WH[HubSpot & Slack Sync]
    A2 -->|Qualified| A3[Agent 3: Outreach Drafter]
    A3 --> QC[Quality Gate Critic]
    QC -->|Score < 75 Rewrite| A3
    QC -->|Approved| WH
    WH --> DONE((END))
```

## Project Structure

```text
lead-gen-portfolio/
├── backend/
│   ├── app/
│   │   ├── main.py                      # FastAPI app factory, CORS & router registration
│   │   ├── core/config.py               # Typed environment settings
│   │   ├── schemas/pipeline.py          # Pydantic schemas for state, research, outreach & webhooks
│   │   ├── db/database.py               # SQLite persistence (runs, webhook_deliveries, config)
│   │   ├── services/
│   │   │   ├── workflow_graph.py        # LangGraph StateGraph, cyclic routers & self-correction loops
│   │   │   ├── scraper.py               # Async website metadata scraper & signal normalizer
│   │   │   ├── web_search.py            # Tavily / Serper / DuckDuckGo web search client
│   │   │   └── webhooks.py              # HubSpot CRM, Slack Block Kit & HMAC custom webhooks
│   │   └── api/routes/                  # pipeline, webhooks, analytics, health routers
│   ├── tests/test_api.py                # Automated tests covering happy path + all cyclic loops
│   ├── requirements.txt
│   └── .env.example
└── frontend/
    └── src/
        ├── App.jsx                      # Executive multi-agent command console
        └── components/
            ├── WorkflowGraph.jsx        # Live LangGraph StateGraph visualizer
            ├── LeadInputPanel.jsx       # Demo presets, lead form & fault-injection simulator
            ├── PipelineInspector.jsx    # Agent 1/2/3 outputs & state transition trace
            ├── IntegrationsPanel.jsx    # HubSpot/Slack/n8n config, cURL & delivery log
            └── RoiCalculatorModal.jsx   # € ROI & payback period calculator
```

## Quick Start

### 1. Backend (FastAPI + LangGraph)

```bash
cd backend
cp .env.example .env   # Optional: add GEMINI_API_KEY, TAVILY_API_KEY, HUBSPOT/SLACK URLs
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```

> Works out of the box even without API keys via deterministic LLM/search fallbacks and verified HubSpot/Slack sandbox payloads.

Run backend tests:

```bash
cd backend
python -m unittest discover -s tests -v
```

### 2. Frontend (React + Vite)

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:5173` in your browser.

## API Endpoints

| Method | Endpoint | Description |
| --- | --- | --- |
| `GET` | `/health` | Health check and active LLM / Search / HubSpot / Slack configuration |
| `GET` | `/api/pipeline/graph` | LangGraph node/edge topology and Mermaid diagram definition |
| `POST` | `/api/pipeline/run` | Execute the autonomous 3-agent LangGraph workflow |
| `GET` | `/api/pipeline/runs` | List persisted pipeline runs from SQLite |
| `GET` / `DELETE` | `/api/pipeline/runs/{run_id}` | Inspect or delete a specific run |
| `POST` | `/api/pipeline/runs/{run_id}/redispatch` | Re-dispatch outreach to HubSpot & Slack |
| `POST` | `/api/webhooks/inbound` | Inbound webhook endpoint for Typeform / Webflow / Zapier |
| `GET` / `PUT` | `/api/webhooks/config` | Read or update HubSpot / Slack / Custom webhook URLs |
| `POST` | `/api/webhooks/test` | Send a connectivity test ping to HubSpot, Slack, or custom webhook |
| `GET` | `/api/webhooks/deliveries` | Audit log of outbound webhook deliveries and JSON payloads |
| `GET` | `/api/autopilot/status` | Live status, countdown, and run count of the autonomous Autopilot worker |
| `POST` | `/api/autopilot/toggle` | Enable/disable hands-free Autopilot mode and configure interval |
| `GET` | `/api/analytics` | Funnel KPIs, fault recovery rate, and estimated € ops savings |
