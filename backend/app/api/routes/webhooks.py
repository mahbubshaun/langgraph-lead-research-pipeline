from fastapi import APIRouter, HTTPException

from app.db.database import (
    get_webhook_config,
    list_webhook_deliveries,
    update_webhook_config,
)
from app.schemas import (
    InboundWebhookPayload,
    LeadInput,
    PipelineRunRecord,
    WebhookConfig,
    WebhookConfigUpdate,
    WebhookDeliveryRecord,
    WebhookTestRequest,
)
from app.services.webhooks import send_test_webhook
from app.services.workflow_graph import run_lead_pipeline

router = APIRouter(prefix="/api/webhooks", tags=["webhooks"])


@router.post("/inbound", response_model=PipelineRunRecord)
async def receive_inbound_webhook(payload: InboundWebhookPayload):
    """Receive an inbound lead from Typeform, Webflow, Zapier, or HubSpot Forms and run the LangGraph workflow."""
    lead_input = LeadInput(
        contact_name=payload.name,
        contact_email=payload.email,
        contact_role=payload.role,
        company_name=payload.company,
        company_url=payload.website,
        inbound_source=payload.source or "External Webhook",
        inbound_message=payload.message,
        simulate_error=payload.simulate_error,
    )
    try:
        lead_input.ensure_has_signal()
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    return await run_lead_pipeline(lead_input)


@router.get("/deliveries", response_model=list[WebhookDeliveryRecord])
def get_deliveries(limit: int = 50):
    return list_webhook_deliveries(limit=min(max(limit, 1), 200))


@router.get("/config", response_model=WebhookConfig)
def read_webhook_config():
    return get_webhook_config()


@router.put("/config", response_model=WebhookConfig)
def save_webhook_config(payload: WebhookConfigUpdate):
    return update_webhook_config(payload)


@router.post("/test", response_model=WebhookDeliveryRecord)
async def test_webhook(payload: WebhookTestRequest):
    return await send_test_webhook(payload.target)

