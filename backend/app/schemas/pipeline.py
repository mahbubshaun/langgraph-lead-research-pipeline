from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator


SimulateErrorMode = Literal[
    "none",
    "scrape_timeout",
    "low_research_confidence",
    "generic_outreach_draft",
]


class LeadInput(BaseModel):
    contact_name: str = Field(default="", max_length=120)
    contact_email: str = Field(default="", max_length=160)
    contact_role: str = Field(default="", max_length=120)
    company_name: str = Field(default="", max_length=160)
    company_url: str = Field(default="", max_length=300)
    inbound_source: str = Field(default="Website Inbound Form", max_length=100)
    inbound_message: str = Field(default="", max_length=2500)
    simulate_error: SimulateErrorMode = "none"

    @field_validator("company_name", "company_url", "inbound_message", mode="before")
    @classmethod
    def _strip_strings(cls, value: Any) -> str:
        return str(value or "").strip()

    def ensure_has_signal(self) -> None:
        if not any(
            [
                self.company_name,
                self.company_url,
                self.contact_email,
                self.inbound_message,
            ]
        ):
            raise ValueError(
                "Provide at least a company name, website URL, email, or inbound message."
            )


class InboundWebhookPayload(BaseModel):
    source: str = Field(default="External Webhook", max_length=100)
    name: str = Field(default="", max_length=120)
    email: str = Field(default="", max_length=160)
    role: str = Field(default="", max_length=120)
    company: str = Field(default="", max_length=160)
    website: str = Field(default="", max_length=300)
    message: str = Field(default="", max_length=2500)
    simulate_error: SimulateErrorMode = "none"


class LeadProfile(BaseModel):
    contact_name: str = "Unknown Contact"
    contact_email: str = ""
    contact_role: str = "Decision Maker"
    company_name: str = "Unknown Company"
    company_domain: str = ""
    company_url: str = ""
    inbound_source: str = "Website Inbound Form"
    page_title: str = ""
    meta_description: str = ""
    extracted_signals: list[str] = Field(default_factory=list)
    pain_points: list[str] = Field(default_factory=list)
    scrape_method: str = "direct_http"


class SearchSource(BaseModel):
    title: str
    url: str = ""
    snippet: str = ""
    provider: str = "web_search"


class ScoreBreakdown(BaseModel):
    industry_fit: int = Field(ge=0, le=25, default=0)
    company_size_fit: int = Field(ge=0, le=25, default=0)
    buying_intent: int = Field(ge=0, le=25, default=0)
    tech_and_ops_signal: int = Field(ge=0, le=25, default=0)


class CompanyResearch(BaseModel):
    company_summary: str = ""
    industry: str = "B2B Technology"
    estimated_size: str = "Unknown"
    funding_stage: str = "Unknown"
    tech_stack: list[str] = Field(default_factory=list)
    recent_signals: list[str] = Field(default_factory=list)
    icp_score: int = Field(ge=0, le=100, default=50)
    icp_tier: Literal["Hot", "Warm", "Nurture", "Disqualified"] = "Warm"
    score_breakdown: ScoreBreakdown = Field(default_factory=ScoreBreakdown)
    score_rationale: str = ""
    research_confidence: float = Field(ge=0.0, le=1.0, default=0.8)
    search_provider: str = "fallback"
    sources: list[SearchSource] = Field(default_factory=list)


class OutreachDraft(BaseModel):
    subject: str = ""
    email_body: str = ""
    personalization_hooks: list[str] = Field(default_factory=list)
    call_to_action: str = ""
    slack_summary: str = ""
    quality_score: int = Field(ge=0, le=100, default=0)
    quality_notes: list[str] = Field(default_factory=list)
    word_count: int = 0


class TraceStep(BaseModel):
    step_index: int
    node: str
    agent_label: str
    status: Literal["completed", "retried", "recovered", "skipped", "failed"]
    attempt: int = 1
    latency_ms: int = 0
    summary: str
    routing_decision: str = ""
    error_detail: str = ""
    timestamp: str


class WebhookDeliveryRecord(BaseModel):
    id: int | None = None
    run_id: str
    target: Literal["hubspot", "slack", "custom"]
    event_type: str
    status: Literal["delivered", "simulated", "failed"]
    http_status: int | None = None
    latency_ms: int = 0
    payload: dict[str, Any] = Field(default_factory=dict)
    response_summary: str = ""
    created_at: str = ""


class PipelineRunRecord(BaseModel):
    run_id: str
    status: Literal["completed", "disqualified", "failed"]
    input_data: LeadInput
    lead_profile: LeadProfile | None = None
    company_research: CompanyResearch | None = None
    outreach_draft: OutreachDraft | None = None
    icp_score: int = 0
    icp_tier: str = "Warm"
    execution_trace: list[TraceStep] = Field(default_factory=list)
    webhook_deliveries: list[WebhookDeliveryRecord] = Field(default_factory=list)
    retry_count: int = 0
    self_corrections: int = 0
    duration_ms: int = 0
    created_at: str
    completed_at: str


class WebhookConfig(BaseModel):
    hubspot_webhook_url: str = ""
    hubspot_access_token_set: bool = False
    slack_webhook_url: str = ""
    custom_webhook_url: str = ""
    min_icp_score: int = 45


class WebhookConfigUpdate(BaseModel):
    hubspot_webhook_url: str = Field(default="", max_length=500)
    slack_webhook_url: str = Field(default="", max_length=500)
    custom_webhook_url: str = Field(default="", max_length=500)
    min_icp_score: int = Field(default=45, ge=0, le=100)


class WebhookTestRequest(BaseModel):
    target: Literal["hubspot", "slack", "custom"]


class AnalyticsResponse(BaseModel):
    total_runs: int
    hot_leads: int
    warm_leads: int
    nurture_leads: int
    disqualified_leads: int
    avg_icp_score: float
    total_self_corrections: int
    recovery_rate: float
    webhook_deliveries_total: int
    webhook_success_rate: float
    estimated_hours_saved: float
    estimated_value_eur: int
    tier_breakdown: dict[str, int]

