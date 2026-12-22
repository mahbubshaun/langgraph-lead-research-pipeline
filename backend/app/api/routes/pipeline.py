from fastapi import APIRouter, HTTPException

from app.db.database import (
    delete_pipeline_run,
    get_pipeline_run,
    list_pipeline_runs,
)
from app.schemas import LeadInput, PipelineRunRecord, WebhookDeliveryRecord
from app.services.webhooks import dispatch_all_webhooks
from app.services.workflow_graph import get_graph_topology, run_lead_pipeline

router = APIRouter(prefix="/api/pipeline", tags=["pipeline"])


@router.get("/graph")
def pipeline_graph_topology():
    return get_graph_topology()


@router.post("/run", response_model=PipelineRunRecord)
async def execute_pipeline(payload: LeadInput):
    try:
        payload.ensure_has_signal()
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    return await run_lead_pipeline(payload)


@router.get("/runs", response_model=list[PipelineRunRecord])
def get_runs(limit: int = 50):
    return list_pipeline_runs(limit=min(max(limit, 1), 200))


@router.get("/runs/{run_id}", response_model=PipelineRunRecord)
def get_run(run_id: str):
    record = get_pipeline_run(run_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Pipeline run not found.")
    return record


@router.delete("/runs/{run_id}")
def remove_run(run_id: str):
    deleted = delete_pipeline_run(run_id)
    if not deleted:
        raise HTTPException(status_code=404, detail="Pipeline run not found.")
    return {"status": "deleted", "run_id": run_id}


@router.post("/runs/{run_id}/redispatch", response_model=list[WebhookDeliveryRecord])
async def redispatch_run_webhooks(run_id: str):
    record = get_pipeline_run(run_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Pipeline run not found.")
    if not record.lead_profile or not record.company_research:
        raise HTTPException(
            status_code=400,
            detail="Run does not have completed lead profile and research data.",
        )

    event_type = (
        "lead.disqualified"
        if record.status == "disqualified" or record.outreach_draft is None
        else "lead.outreach_redispatched"
    )
    return await dispatch_all_webhooks(
        run_id=record.run_id,
        profile=record.lead_profile,
        research=record.company_research,
        draft=record.outreach_draft,
        event_type=event_type,
    )

