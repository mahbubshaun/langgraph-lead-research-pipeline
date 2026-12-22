from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.db.database import enqueue_lead, list_queue_items
from app.schemas import LeadInput
from app.services.autopilot import (
    AutopilotConfigRequest,
    AutopilotStatus,
    autopilot,
)
from app.services.datasources import parse_and_enqueue_csv

router = APIRouter(prefix="/api/autopilot", tags=["autopilot"])


class CsvUploadRequest(BaseModel):
    csv_text: str = Field(..., min_length=5, max_length=250_000)
    source_name: str = Field(default="CSV Bulk Upload", max_length=100)
    auto_start: bool = True


@router.get("/status", response_model=AutopilotStatus)
def get_autopilot_status():
    return autopilot.get_status()


@router.post("/toggle", response_model=AutopilotStatus)
def toggle_autopilot(payload: AutopilotConfigRequest):
    return autopilot.configure(payload)


@router.get("/queue")
def get_queue(limit: int = 50):
    return {
        "items": list_queue_items(limit=min(max(limit, 1), 200)),
        "status": autopilot.get_status().model_dump(),
    }


@router.post("/queue")
def add_to_queue(lead: LeadInput):
    try:
        lead.ensure_has_signal()
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    queue_id = enqueue_lead(lead, source_name=lead.inbound_source or "API Queue")
    autopilot.wake()
    return {"status": "queued", "queue_id": queue_id}


@router.post("/upload-csv")
def upload_csv_leads(payload: CsvUploadRequest):
    added = parse_and_enqueue_csv(payload.csv_text, source_name=payload.source_name)
    if added == 0:
        raise HTTPException(
            status_code=422,
            detail="No valid lead rows found. Include columns like company_name, company_url, contact_name, contact_email, inbound_message.",
        )
    if payload.auto_start:
        autopilot.configure(
            AutopilotConfigRequest(enabled=True, source_type="queue")
        )
    else:
        autopilot.wake()
    return {
        "status": "queued",
        "rows_enqueued": added,
        "autopilot": autopilot.get_status().model_dump(),
    }
