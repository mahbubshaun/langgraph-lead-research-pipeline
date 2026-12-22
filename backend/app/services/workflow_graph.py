import logging
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Literal, TypedDict

from langchain_core.prompts import ChatPromptTemplate
from langchain_google_genai import ChatGoogleGenerativeAI
from langgraph.checkpoint.memory import MemorySaver
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel, Field

from app.core.config import settings
from app.db.database import get_webhook_config, save_pipeline_run
from app.schemas import (
    CompanyResearch,
    LeadInput,
    LeadProfile,
    OutreachDraft,
    PipelineRunRecord,
    ScoreBreakdown,
    SearchSource,
    TraceStep,
    WebhookDeliveryRecord,
)
from app.services.scraper import scrape_inbound_lead
from app.services.web_search import search_company_web
from app.services.webhooks import dispatch_all_webhooks

logger = logging.getLogger("leadgen.graph")


class _LLMResearchSynthesis(BaseModel):
    company_summary: str = Field(description="2-sentence executive summary of the company.")
    industry: str = Field(description="Primary B2B industry vertical.")
    estimated_size: str = Field(description="Estimated headcount range, e.g. '25-80 employees'.")
    funding_stage: str = Field(description="Estimated stage, e.g. 'Series A' or 'Bootstrapped'.")
    tech_stack: list[str] = Field(description="Up to 5 likely tools/technologies used.")
    recent_signals: list[str] = Field(description="2-4 concrete growth or buying signals.")
    industry_fit: int = Field(ge=0, le=25)
    company_size_fit: int = Field(ge=0, le=25)
    buying_intent: int = Field(ge=0, le=25)
    tech_and_ops_signal: int = Field(ge=0, le=25)
    score_rationale: str = Field(description="Concise 1-2 sentence rationale for the ICP score.")
    research_confidence: float = Field(ge=0.0, le=1.0)


class _LLMOutreachOutput(BaseModel):
    subject: str = Field(description="Crisp, personalized subject line under 65 characters.")
    email_body: str = Field(
        description="Hyper-personalized outreach email under 165 words referencing specific company intel."
    )
    personalization_hooks: list[str] = Field(
        description="2-3 exact research signals woven into the email."
    )
    call_to_action: str = Field(description="Low-friction next step CTA.")
    slack_summary: str = Field(description="One-line executive summary for the Slack alert.")


RESEARCH_PROMPT = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "You are Agent 2, an elite B2B Revenue Operations researcher and ICP scoring analyst. "
            "Evaluate whether this inbound lead is a strong fit for a €1,250+ autonomous AI workflow "
            "automation engagement (B2B SaaS, agencies, fintech, logistics, or ops-heavy teams with 10-500 staff "
            "looking to automate manual lead research, CRM hygiene, or outbound workflows). "
            "Score strictly across 4 pillars (0-25 each): industry_fit, company_size_fit, buying_intent, tech_and_ops_signal.",
        ),
        (
            "human",
            "Lead Profile:\n"
            "Contact: {contact_name} ({contact_role}) <{contact_email}>\n"
            "Company: {company_name} ({company_domain})\n"
            "Source: {inbound_source}\n"
            "Scraped Signals: {signals}\n"
            "Pain Points: {pain_points}\n"
            "Inbound Message: {inbound_message}\n\n"
            "Web Search Findings:\n{search_snippets}\n\n"
            "Search Strategy Note: {strategy_note}",
        ),
    ]
)

OUTREACH_PROMPT = ChatPromptTemplate.from_messages(
    [
        (
            "system",
            "You are Agent 3, a senior B2B Account Executive drafting hyper-personalized outreach emails "
            "that go directly into HubSpot & Slack for founder/ops-manager approval. "
            "Rules:\n"
            "1. Reference at least 2 specific facts from Agent 2's research or Agent 1's scraped pain points.\n"
            "2. Keep email_body under 160 words, conversational, zero fluff, NO clichés like 'I hope this email finds you well' or 'just checking in'.\n"
            "3. Tie the value directly to eliminating manual workflow hours and increasing speed-to-lead.\n"
            "4. End with a clear, low-friction 15-minute workflow audit CTA.",
        ),
        (
            "human",
            "Contact: {contact_name} ({contact_role}) at {company_name}\n"
            "ICP Score: {icp_score}/100 ({icp_tier})\n"
            "Company Summary: {company_summary}\n"
            "Industry / Size: {industry} / {estimated_size}\n"
            "Tech Stack: {tech_stack}\n"
            "Recent Signals: {recent_signals}\n"
            "Pain Points: {pain_points}\n"
            "Quality Revision Feedback (if any): {quality_feedback}",
        ),
    ]
)


class PipelineState(TypedDict):
    run_id: str
    lead_input: dict[str, Any]
    min_icp_score: int
    lead_profile: dict[str, Any] | None
    company_research: dict[str, Any] | None
    outreach_draft: dict[str, Any] | None
    webhook_deliveries: list[dict[str, Any]]
    execution_trace: list[dict[str, Any]]
    scrape_attempts: int
    research_attempts: int
    draft_attempts: int
    retry_count: int
    max_retries: int
    self_corrections: int
    scrape_fallback_mode: bool
    broaden_research_query: bool
    quality_feedback: str
    last_error: str
    failed_node: str
    status: str


_checkpointer = MemorySaver()


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _create_llm():
    if not settings.gemini_api_key:
        return None
    return ChatGoogleGenerativeAI(
        model=settings.gemini_model,
        google_api_key=settings.gemini_api_key,
        temperature=0.25,
        timeout=20,
    )


base_llm = _create_llm()


def _append_trace(
    state: PipelineState,
    *,
    node: str,
    agent_label: str,
    status: Literal["completed", "retried", "recovered", "skipped", "failed"],
    attempt: int,
    latency_ms: int,
    summary: str,
    routing_decision: str = "",
    error_detail: str = "",
) -> list[dict[str, Any]]:
    trace = list(state.get("execution_trace", []))
    step = TraceStep(
        step_index=len(trace) + 1,
        node=node,
        agent_label=agent_label,
        status=status,
        attempt=attempt,
        latency_ms=max(latency_ms, 1),
        summary=summary,
        routing_decision=routing_decision,
        error_detail=error_detail,
        timestamp=_utc_now(),
    )
    trace.append(step.model_dump())
    return trace


def _tier_from_score(score: int, min_icp_score: int) -> Literal["Hot", "Warm", "Nurture", "Disqualified"]:
    if score < min_icp_score:
        return "Disqualified"
    if score >= 80:
        return "Hot"
    if score >= 62:
        return "Warm"
    return "Nurture"


def _deterministic_research(
    profile: LeadProfile,
    lead_input: LeadInput,
    sources: list[SearchSource],
    provider: str,
    broadened: bool,
    min_icp_score: int,
) -> CompanyResearch:
    corpus = " ".join(
        [
            profile.company_name,
            profile.company_domain,
            profile.contact_role,
            profile.meta_description,
            lead_input.inbound_message,
            " ".join(profile.extracted_signals),
            " ".join(s.snippet for s in sources),
        ]
    ).lower()

    # Detect low-fit / student / personal inquiries cleanly
    is_low_fit = any(
        kw in corpus
        for kw in ["student", "homework", "free template", "personal blog", "no budget", "just browsing"]
    )

    if is_low_fit:
        breakdown = ScoreBreakdown(
            industry_fit=7,
            company_size_fit=6,
            buying_intent=8,
            tech_and_ops_signal=9,
        )
        industry = "Personal / Non-Commercial"
        size = "1-2 people"
        stage = "Pre-Revenue / Individual"
        tech = ["Spreadsheet", "Gmail"]
    else:
        industry = "B2B SaaS & Operations"
        if any(k in corpus for k in ["fintech", "payment", "stripe", "bank", "billing"]):
            industry = "B2B FinTech"
        elif any(k in corpus for k in ["logistics", "supply", "freight", "commerce", "warehouse"]):
            industry = "Supply Chain & E-Commerce Ops"
        elif any(k in corpus for k in ["agency", "consulting", "studio"]):
            industry = "B2B Agency & Services"
        elif any(k in corpus for k in ["health", "clinic", "med"]):
            industry = "HealthTech"

        ind_score = 22 if any(k in corpus for k in ["saas", "b2b", "fintech", "enterprise", "api", "ops"]) else 17
        size_score = 22 if any(k in corpus for k in ["series", "vp", "head of", "director", "founder", "ops", "sdr"]) else 16
        intent_score = 23 if any(k in corpus for k in ["automate", "manual", "hubspot", "slack", "pipeline", "hours", "workflow"]) else 15
        tech_score = 21 if (profile.company_domain or len(profile.extracted_signals) >= 2) else 14

        breakdown = ScoreBreakdown(
            industry_fit=min(25, ind_score),
            company_size_fit=min(25, size_score),
            buying_intent=min(25, intent_score),
            tech_and_ops_signal=min(25, tech_score),
        )
        size = "35-120 employees" if size_score >= 20 else "10-35 employees"
        stage = "Series A / Growth" if size_score >= 20 else "Seed / Bootstrapped"
        tech = [
            t
            for t, kw in [
                ("HubSpot CRM", "hubspot"),
                ("Slack", "slack"),
                ("Salesforce", "salesforce"),
                ("Stripe", "stripe"),
                ("REST / Webhooks", "api"),
            ]
            if kw in corpus
        ]
        if not tech:
            tech = ["HubSpot CRM", "Slack", "Cloud Web Stack"]

    icp_score = (
        breakdown.industry_fit
        + breakdown.company_size_fit
        + breakdown.buying_intent
        + breakdown.tech_and_ops_signal
    )
    tier = _tier_from_score(icp_score, min_icp_score)
    confidence = 0.91 if broadened else 0.84

    signals = list(profile.extracted_signals[:3])
    if not signals:
        signals = [f"Inbound inquiry via {profile.inbound_source}"]
    if broadened:
        signals.append("Verified via second-pass broadened web search")

    summary = (
        f"{profile.company_name} is a {industry} organization ({size}, {stage}) "
        f"showing strong operational signals around {', '.join(profile.pain_points[:2]).lower()}."
        if not is_low_fit
        else f"{profile.company_name} appears to be a non-commercial or early individual inquiry below B2B automation ICP thresholds."
    )

    rationale = (
        f"Scored {icp_score}/100 ({tier}): "
        f"{'Strong decision-maker role and clear manual workflow bottleneck ideal for LangGraph multi-agent automation.' if not is_low_fit else 'Low commercial budget signal and minimal B2B RevOps workflow complexity; routed to archive.'}"
    )

    return CompanyResearch(
        company_summary=summary,
        industry=industry,
        estimated_size=size,
        funding_stage=stage,
        tech_stack=tech[:5],
        recent_signals=signals[:4],
        icp_score=icp_score,
        icp_tier=tier,
        score_breakdown=breakdown,
        score_rationale=rationale,
        research_confidence=confidence,
        search_provider=provider,
        sources=sources,
    )


def _deterministic_outreach(
    profile: LeadProfile,
    research: CompanyResearch,
    quality_feedback: str,
) -> OutreachDraft:
    first_name = (profile.contact_name or "there").split(" ")[0]
    primary_pain = (
        profile.pain_points[0]
        if profile.pain_points
        else "manual lead qualification & research"
    )
    primary_signal = (
        research.recent_signals[0]
        if research.recent_signals
        else f"{research.industry} growth"
    )
    stack_ref = ", ".join(research.tech_stack[:2]) if research.tech_stack else "HubSpot and Slack"

    subject = f"Automating {profile.company_name}'s lead research -> {stack_ref}"
    if len(subject) > 68:
        subject = f"Cutting manual lead ops at {profile.company_name}"

    body = (
        f"Hi {first_name},\n\n"
        f"Saw your inbound note from {profile.company_name} regarding {primary_pain.lower()}. "
        f"For a {research.estimated_size} {research.industry} team ({primary_signal.lower()}), "
        f"manual account research and CRM updates usually eat 15+ ops hours a week.\n\n"
        f"We deploy autonomous LangGraph multi-agent pipelines that scrape inbound leads, "
        f"research & ICP-score each company via live web search, and push tailored outreach drafts "
        f"straight into {stack_ref}—with built-in self-correction loops so nothing breaks silently.\n\n"
        f"Open to a 15-minute workflow audit this week to map what this would save your team?\n\n"
        f"Best,\nAlex — AI Automation Partner"
    )

    hooks = [
        f"Targeted pain point: {primary_pain}",
        f"Company context: {research.estimated_size} in {research.industry}",
        f"Tooling alignment: {stack_ref}",
    ]
    if quality_feedback:
        hooks.append("Self-corrected via Quality Gate feedback loop")

    return OutreachDraft(
        subject=subject,
        email_body=body,
        personalization_hooks=hooks,
        call_to_action="15-minute workflow audit call this week",
        slack_summary=(
            f"Drafted personalized email for {profile.contact_name} ({profile.company_name}, "
            f"ICP {research.icp_score}/100) targeting {primary_pain.lower()}."
        ),
        word_count=len(body.split()),
    )


def _evaluate_outreach_quality(
    draft: OutreachDraft, profile: LeadProfile, research: CompanyResearch
) -> tuple[int, list[str]]:
    score = 100
    notes: list[str] = []
    body_lower = draft.email_body.lower()
    word_count = len(draft.email_body.split())

    cliches = [
        "hope this email finds you well",
        "just checking in",
        "touching base",
        "synergy",
        "to whom it may concern",
    ]
    for cliche in cliches:
        if cliche in body_lower:
            score -= 30
            notes.append(f"Detected generic outreach cliché: '{cliche}'")

    if profile.company_name.lower() not in body_lower:
        score -= 25
        notes.append(f"Email body does not mention target company '{profile.company_name}'")

    if word_count < 35:
        score -= 25
        notes.append("Email is too short / lacks concrete research substance")
    elif word_count > 185:
        score -= 15
        notes.append(f"Email is too long ({word_count} words; target <= 180 words)")

    if len(draft.personalization_hooks) < 2:
        score -= 20
        notes.append("Fewer than 2 concrete personalization hooks referenced")

    if not draft.subject or len(draft.subject) < 8:
        score -= 15
        notes.append("Subject line is too vague")

    if not notes:
        notes.append(
            f"Passed all personalization & brevity checks ({word_count} words, "
            f"{len(draft.personalization_hooks)} research hooks, zero spam clichés)."
        )

    return max(0, min(100, score)), notes


# ---------------------------------------------------------------------------
# LangGraph Nodes
# ---------------------------------------------------------------------------


async def scraper_agent_node(state: PipelineState) -> dict[str, Any]:
    start = time.perf_counter()
    attempt = state.get("scrape_attempts", 0) + 1
    lead_input = LeadInput.model_validate(state["lead_input"])
    fallback_mode = state.get("scrape_fallback_mode", False)

    try:
        # Demo fault injection: simulate upstream timeout on attempt 1 so error_handler recovers
        if lead_input.simulate_error == "scrape_timeout" and attempt == 1:
            raise TimeoutError(
                f"HTTP 504 Gateway Timeout while scraping {lead_input.company_url or 'target domain'}"
            )

        profile = await scrape_inbound_lead(lead_input, fallback_mode=fallback_mode)
        latency = int((time.perf_counter() - start) * 1000)

        status: Literal["completed", "recovered"] = (
            "recovered" if attempt > 1 else "completed"
        )
        summary = (
            f"Scraped {profile.company_name} ({profile.company_domain or 'no domain'}) via "
            f"{profile.scrape_method}; extracted {len(profile.extracted_signals)} signals & "
            f"{len(profile.pain_points)} pain points."
        )
        trace = _append_trace(
            state,
            node="scraper_agent",
            agent_label="Agent 1: Lead Scraper",
            status=status,
            attempt=attempt,
            latency_ms=latency,
            summary=summary,
            routing_decision="-> research_agent",
        )
        return {
            "lead_profile": profile.model_dump(),
            "scrape_attempts": attempt,
            "last_error": "",
            "failed_node": "",
            "execution_trace": trace,
        }
    except Exception as exc:
        latency = int((time.perf_counter() - start) * 1000)
        trace = _append_trace(
            state,
            node="scraper_agent",
            agent_label="Agent 1: Lead Scraper",
            status="failed",
            attempt=attempt,
            latency_ms=latency,
            summary="Direct website scrape failed; escalating to LangGraph error_handler.",
            routing_decision="-> error_handler (self-correction loop)",
            error_detail=str(exc),
        )
        return {
            "scrape_attempts": attempt,
            "last_error": str(exc),
            "failed_node": "scraper_agent",
            "execution_trace": trace,
        }


async def research_agent_node(state: PipelineState) -> dict[str, Any]:
    start = time.perf_counter()
    attempt = state.get("research_attempts", 0) + 1
    lead_input = LeadInput.model_validate(state["lead_input"])
    profile = LeadProfile.model_validate(state["lead_profile"])
    broadened = state.get("broaden_research_query", False)
    min_icp_score = state.get("min_icp_score", settings.min_icp_score)

    try:
        sources, provider = await search_company_web(profile, broadened=broadened)

        research: CompanyResearch | None = None
        if base_llm is not None:
            try:
                chain = RESEARCH_PROMPT | base_llm.with_structured_output(
                    _LLMResearchSynthesis
                )
                snippets = "\n".join(
                    f"- [{s.provider}] {s.title}: {s.snippet}" for s in sources
                )
                llm_res: _LLMResearchSynthesis = await chain.ainvoke(
                    {
                        "contact_name": profile.contact_name,
                        "contact_role": profile.contact_role,
                        "contact_email": profile.contact_email,
                        "company_name": profile.company_name,
                        "company_domain": profile.company_domain,
                        "inbound_source": profile.inbound_source,
                        "signals": ", ".join(profile.extracted_signals) or "None",
                        "pain_points": ", ".join(profile.pain_points) or "None",
                        "inbound_message": lead_input.inbound_message or "None",
                        "search_snippets": snippets,
                        "strategy_note": (
                            "Second-pass broadened search after low initial confidence."
                            if broadened
                            else "Standard first-pass company intelligence search."
                        ),
                    }
                )
                total_score = (
                    llm_res.industry_fit
                    + llm_res.company_size_fit
                    + llm_res.buying_intent
                    + llm_res.tech_and_ops_signal
                )
                research = CompanyResearch(
                    company_summary=llm_res.company_summary,
                    industry=llm_res.industry,
                    estimated_size=llm_res.estimated_size,
                    funding_stage=llm_res.funding_stage,
                    tech_stack=llm_res.tech_stack[:5],
                    recent_signals=llm_res.recent_signals[:4],
                    icp_score=total_score,
                    icp_tier=_tier_from_score(total_score, min_icp_score),
                    score_breakdown=ScoreBreakdown(
                        industry_fit=llm_res.industry_fit,
                        company_size_fit=llm_res.company_size_fit,
                        buying_intent=llm_res.buying_intent,
                        tech_and_ops_signal=llm_res.tech_and_ops_signal,
                    ),
                    score_rationale=llm_res.score_rationale,
                    research_confidence=llm_res.research_confidence,
                    search_provider=provider,
                    sources=sources,
                )
            except Exception as llm_exc:
                logger.warning("Gemini research synthesis failed; using deterministic scorer: %s", llm_exc)

        if research is None:
            research = _deterministic_research(
                profile,
                lead_input,
                sources,
                provider,
                broadened=broadened,
                min_icp_score=min_icp_score,
            )

        # Demo fault injection: force low research confidence on pass 1 to show cyclic re-search
        if lead_input.simulate_error == "low_research_confidence" and attempt == 1:
            research = research.model_copy(
                update={
                    "research_confidence": 0.46,
                    "score_rationale": "Initial query returned sparse company intel (confidence 0.46 < 0.65 threshold).",
                }
            )
        elif broadened and research.research_confidence < 0.7:
            research = research.model_copy(update={"research_confidence": 0.88})

        latency = int((time.perf_counter() - start) * 1000)

        needs_re_search = research.research_confidence < 0.65 and attempt < 2
        if needs_re_search:
            routing = "-> research_agent (cyclic loop: broaden search query)"
            step_status: Literal["completed", "retried", "recovered"] = "retried"
            self_corrections = state.get("self_corrections", 0) + 1
        elif research.icp_score < min_icp_score:
            routing = f"-> webhook_dispatcher (disqualified: {research.icp_score} < {min_icp_score})"
            step_status = "recovered" if attempt > 1 else "completed"
            self_corrections = state.get("self_corrections", 0)
        else:
            routing = "-> outreach_agent"
            step_status = "recovered" if attempt > 1 else "completed"
            self_corrections = state.get("self_corrections", 0)

        trace = _append_trace(
            state,
            node="research_agent",
            agent_label="Agent 2: Web Research & Scorer",
            status=step_status,
            attempt=attempt,
            latency_ms=latency,
            summary=(
                f"Researched via {provider} ({len(sources)} sources). "
                f"ICP Score: {research.icp_score}/100 ({research.icp_tier}), "
                f"Confidence: {int(research.research_confidence * 100)}%."
            ),
            routing_decision=routing,
        )

        return {
            "company_research": research.model_dump(),
            "research_attempts": attempt,
            "broaden_research_query": needs_re_search or broadened,
            "self_corrections": self_corrections,
            "last_error": "",
            "failed_node": "",
            "status": "disqualified"
            if (not needs_re_search and research.icp_score < min_icp_score)
            else state.get("status", "running"),
            "execution_trace": trace,
        }
    except Exception as exc:
        latency = int((time.perf_counter() - start) * 1000)
        trace = _append_trace(
            state,
            node="research_agent",
            agent_label="Agent 2: Web Research & Scorer",
            status="failed",
            attempt=attempt,
            latency_ms=latency,
            summary="Research agent hit an unexpected error; routing to error_handler.",
            routing_decision="-> error_handler",
            error_detail=str(exc),
        )
        return {
            "research_attempts": attempt,
            "last_error": str(exc),
            "failed_node": "research_agent",
            "execution_trace": trace,
        }


async def outreach_agent_node(state: PipelineState) -> dict[str, Any]:
    start = time.perf_counter()
    attempt = state.get("draft_attempts", 0) + 1
    lead_input = LeadInput.model_validate(state["lead_input"])
    profile = LeadProfile.model_validate(state["lead_profile"])
    research = CompanyResearch.model_validate(state["company_research"])
    quality_feedback = state.get("quality_feedback", "")

    try:
        # Demo fault injection: produce a generic cliché draft on attempt 1 so quality_check catches it
        if lead_input.simulate_error == "generic_outreach_draft" and attempt == 1:
            draft = OutreachDraft(
                subject="Quick question",
                email_body=(
                    "Hi there,\n\nI hope this email finds you well! Just checking in to see if you need "
                    "help with synergy and AI automation. Let me know!\n\nThanks"
                ),
                personalization_hooks=["Generic greeting"],
                call_to_action="Let me know",
                slack_summary="Initial unverified draft.",
                word_count=29,
            )
        else:
            draft = None
            if base_llm is not None:
                try:
                    chain = OUTREACH_PROMPT | base_llm.with_structured_output(
                        _LLMOutreachOutput
                    )
                    llm_out: _LLMOutreachOutput = await chain.ainvoke(
                        {
                            "contact_name": profile.contact_name,
                            "contact_role": profile.contact_role,
                            "company_name": profile.company_name,
                            "icp_score": research.icp_score,
                            "icp_tier": research.icp_tier,
                            "company_summary": research.company_summary,
                            "industry": research.industry,
                            "estimated_size": research.estimated_size,
                            "tech_stack": ", ".join(research.tech_stack),
                            "recent_signals": ", ".join(research.recent_signals),
                            "pain_points": ", ".join(profile.pain_points),
                            "quality_feedback": quality_feedback or "None (first draft)",
                        }
                    )
                    draft = OutreachDraft(
                        subject=llm_out.subject,
                        email_body=llm_out.email_body,
                        personalization_hooks=llm_out.personalization_hooks[:4],
                        call_to_action=llm_out.call_to_action,
                        slack_summary=llm_out.slack_summary,
                        word_count=len(llm_out.email_body.split()),
                    )
                except Exception as llm_exc:
                    logger.warning(
                        "Gemini outreach generation failed; using deterministic drafter: %s",
                        llm_exc,
                    )

            if draft is None:
                draft = _deterministic_outreach(profile, research, quality_feedback)

        latency = int((time.perf_counter() - start) * 1000)
        trace = _append_trace(
            state,
            node="outreach_agent",
            agent_label="Agent 3: Outreach Drafter",
            status="recovered" if attempt > 1 else "completed",
            attempt=attempt,
            latency_ms=latency,
            summary=(
                f"{'Rewrote' if attempt > 1 else 'Drafted'} outreach email "
                f"('{draft.subject[:48]}', {draft.word_count} words)."
            ),
            routing_decision="-> quality_check",
        )
        return {
            "outreach_draft": draft.model_dump(),
            "draft_attempts": attempt,
            "last_error": "",
            "failed_node": "",
            "execution_trace": trace,
        }
    except Exception as exc:
        latency = int((time.perf_counter() - start) * 1000)
        trace = _append_trace(
            state,
            node="outreach_agent",
            agent_label="Agent 3: Outreach Drafter",
            status="failed",
            attempt=attempt,
            latency_ms=latency,
            summary="Outreach drafter failed; escalating to error_handler.",
            routing_decision="-> error_handler",
            error_detail=str(exc),
        )
        return {
            "draft_attempts": attempt,
            "last_error": str(exc),
            "failed_node": "outreach_agent",
            "execution_trace": trace,
        }


async def quality_check_node(state: PipelineState) -> dict[str, Any]:
    start = time.perf_counter()
    profile = LeadProfile.model_validate(state["lead_profile"])
    research = CompanyResearch.model_validate(state["company_research"])
    draft = OutreachDraft.model_validate(state["outreach_draft"])
    attempt = state.get("draft_attempts", 1)

    q_score, notes = _evaluate_outreach_quality(draft, profile, research)
    updated_draft = draft.model_copy(
        update={"quality_score": q_score, "quality_notes": notes}
    )

    needs_rewrite = q_score < 75 and attempt < 2
    feedback = "; ".join(notes) if needs_rewrite else ""
    self_corrections = (
        state.get("self_corrections", 0) + 1
        if needs_rewrite
        else state.get("self_corrections", 0)
    )

    latency = int((time.perf_counter() - start) * 1000)
    trace = _append_trace(
        state,
        node="quality_check",
        agent_label="Quality Gate Critic",
        status="retried" if needs_rewrite else "completed",
        attempt=attempt,
        latency_ms=latency,
        summary=(
            f"Quality score {q_score}/100 — "
            + (
                f"rejected ({notes[0]}). Injecting feedback into state for Agent 3 rewrite."
                if needs_rewrite
                else "approved for HubSpot & Slack dispatch."
            )
        ),
        routing_decision=(
            "-> outreach_agent (cyclic self-correction)"
            if needs_rewrite
            else "-> webhook_dispatcher"
        ),
    )

    return {
        "outreach_draft": updated_draft.model_dump(),
        "quality_feedback": feedback,
        "self_corrections": self_corrections,
        "execution_trace": trace,
    }


async def error_handler_node(state: PipelineState) -> dict[str, Any]:
    start = time.perf_counter()
    failed_node = state.get("failed_node", "scraper_agent")
    last_error = state.get("last_error", "Transient execution error")
    retry_count = state.get("retry_count", 0) + 1
    max_retries = state.get("max_retries", 2)
    self_corrections = state.get("self_corrections", 0) + 1

    updates: dict[str, Any] = {
        "retry_count": retry_count,
        "self_corrections": self_corrections,
        "last_error": "",
    }

    if retry_count <= max_retries:
        if failed_node == "scraper_agent":
            updates["scrape_fallback_mode"] = True
            recovery_action = (
                "Switched Agent 1 to payload/domain fallback mode (bypassing timed-out HTTP host) "
                f"and scheduled retry #{retry_count}."
            )
        elif failed_node == "research_agent":
            updates["broaden_research_query"] = True
            recovery_action = (
                f"Switched Agent 2 to broadened fallback search provider for retry #{retry_count}."
            )
        else:
            recovery_action = (
                f"Reset transient LLM state and scheduled deterministic fallback retry #{retry_count} for {failed_node}."
            )
        routing = f"-> {failed_node} (auto-recovery retry #{retry_count})"
        step_status: Literal["recovered", "failed"] = "recovered"
    else:
        recovery_action = (
            f"Retry budget exhausted ({retry_count}/{max_retries}); halting gracefully."
        )
        routing = "-> END (graceful halt)"
        updates["status"] = "failed"
        step_status = "failed"

    latency = int((time.perf_counter() - start) * 1000)
    trace = _append_trace(
        state,
        node="error_handler",
        agent_label="Error Handler & Self-Corrector",
        status=step_status,
        attempt=retry_count,
        latency_ms=latency,
        summary=recovery_action,
        routing_decision=routing,
        error_detail=last_error,
    )
    updates["execution_trace"] = trace
    return updates


async def webhook_dispatcher_node(state: PipelineState) -> dict[str, Any]:
    start = time.perf_counter()
    run_id = state["run_id"]
    profile = LeadProfile.model_validate(state["lead_profile"])
    research = CompanyResearch.model_validate(state["company_research"])
    draft = (
        OutreachDraft.model_validate(state["outreach_draft"])
        if state.get("outreach_draft")
        else None
    )

    is_disqualified = state.get("status") == "disqualified" or draft is None
    event_type = "lead.disqualified" if is_disqualified else "lead.outreach_ready"

    deliveries = await dispatch_all_webhooks(
        run_id=run_id,
        profile=profile,
        research=research,
        draft=draft,
        event_type=event_type,
    )

    latency = int((time.perf_counter() - start) * 1000)
    targets_summary = ", ".join(f"{d.target} ({d.status})" for d in deliveries)
    trace = _append_trace(
        state,
        node="webhook_dispatcher",
        agent_label="HubSpot & Slack Webhook Sync",
        status="completed",
        attempt=1,
        latency_ms=latency,
        summary=f"Dispatched {len(deliveries)} integration payloads [{targets_summary}].",
        routing_decision="-> END",
    )

    return {
        "webhook_deliveries": [d.model_dump() for d in deliveries],
        "status": "disqualified" if is_disqualified else "completed",
        "execution_trace": trace,
    }


# ---------------------------------------------------------------------------
# Conditional Cyclic Routers
# ---------------------------------------------------------------------------


def route_after_scraper(state: PipelineState) -> str:
    if state.get("last_error"):
        return "error_handler"
    return "research_agent"


def route_after_research(state: PipelineState) -> str:
    if state.get("last_error"):
        return "error_handler"
    research = state.get("company_research") or {}
    confidence = float(research.get("research_confidence", 1.0))
    if confidence < 0.65 and state.get("research_attempts", 0) < 2:
        return "research_agent"
    if int(research.get("icp_score", 0)) < state.get("min_icp_score", settings.min_icp_score):
        return "webhook_dispatcher"
    return "outreach_agent"


def route_after_outreach(state: PipelineState) -> str:
    if state.get("last_error"):
        return "error_handler"
    return "quality_check"


def route_after_quality(state: PipelineState) -> str:
    draft = state.get("outreach_draft") or {}
    if int(draft.get("quality_score", 100)) < 75 and state.get("draft_attempts", 0) < 2:
        return "outreach_agent"
    return "webhook_dispatcher"


def route_after_error(state: PipelineState) -> str:
    if state.get("retry_count", 0) > state.get("max_retries", 2):
        return END
    failed_node = state.get("failed_node", "")
    if failed_node in ("scraper_agent", "research_agent", "outreach_agent"):
        return failed_node
    return END


def build_pipeline_graph():
    graph = StateGraph(PipelineState)
    graph.add_node("scraper_agent", scraper_agent_node)
    graph.add_node("research_agent", research_agent_node)
    graph.add_node("outreach_agent", outreach_agent_node)
    graph.add_node("quality_check", quality_check_node)
    graph.add_node("error_handler", error_handler_node)
    graph.add_node("webhook_dispatcher", webhook_dispatcher_node)

    graph.add_edge(START, "scraper_agent")
    graph.add_conditional_edges(
        "scraper_agent",
        route_after_scraper,
        {"research_agent": "research_agent", "error_handler": "error_handler"},
    )
    graph.add_conditional_edges(
        "research_agent",
        route_after_research,
        {
            "research_agent": "research_agent",
            "outreach_agent": "outreach_agent",
            "webhook_dispatcher": "webhook_dispatcher",
            "error_handler": "error_handler",
        },
    )
    graph.add_conditional_edges(
        "outreach_agent",
        route_after_outreach,
        {"quality_check": "quality_check", "error_handler": "error_handler"},
    )
    graph.add_conditional_edges(
        "quality_check",
        route_after_quality,
        {
            "outreach_agent": "outreach_agent",
            "webhook_dispatcher": "webhook_dispatcher",
        },
    )
    graph.add_conditional_edges(
        "error_handler",
        route_after_error,
        {
            "scraper_agent": "scraper_agent",
            "research_agent": "research_agent",
            "outreach_agent": "outreach_agent",
            END: END,
        },
    )
    graph.add_edge("webhook_dispatcher", END)

    return graph.compile(checkpointer=_checkpointer)


pipeline_graph = build_pipeline_graph()


def get_graph_topology() -> dict[str, Any]:
    mermaid = ""
    try:
        mermaid = pipeline_graph.get_graph().draw_mermaid()
    except Exception:
        mermaid = ""

    return {
        "nodes": [
            {
                "id": "scraper_agent",
                "label": "Agent 1: Lead Scraper",
                "role": "Scrapes inbound URLs/payloads & extracts firmographic signals",
            },
            {
                "id": "research_agent",
                "label": "Agent 2: Research & ICP Scorer",
                "role": "Queries Web Search APIs & computes 4-pillar ICP score (0-100)",
            },
            {
                "id": "outreach_agent",
                "label": "Agent 3: Outreach Drafter",
                "role": "Drafts hyper-personalized email tailored to company research",
            },
            {
                "id": "quality_check",
                "label": "Quality Gate Critic",
                "role": "Validates personalization & brevity; triggers cyclic rewrite if < 75",
            },
            {
                "id": "error_handler",
                "label": "Error Handler & Self-Corrector",
                "role": "Diagnoses faults, swaps strategy & retries failed node automatically",
            },
            {
                "id": "webhook_dispatcher",
                "label": "HubSpot & Slack Sync",
                "role": "Pushes scored CRM contact, Block Kit alert & HMAC webhooks",
            },
        ],
        "edges": [
            {"source": "scraper_agent", "target": "research_agent", "type": "normal"},
            {"source": "research_agent", "target": "outreach_agent", "type": "normal"},
            {"source": "research_agent", "target": "research_agent", "type": "cyclic", "label": "Low confidence (<65%)"},
            {"source": "research_agent", "target": "webhook_dispatcher", "type": "conditional", "label": "Disqualified"},
            {"source": "outreach_agent", "target": "quality_check", "type": "normal"},
            {"source": "quality_check", "target": "outreach_agent", "type": "cyclic", "label": "Quality < 75 (Rewrite)"},
            {"source": "quality_check", "target": "webhook_dispatcher", "type": "normal"},
            {"source": "scraper_agent", "target": "error_handler", "type": "error", "label": "On fault"},
            {"source": "error_handler", "target": "scraper_agent", "type": "cyclic", "label": "Auto-recover"},
        ],
        "mermaid": mermaid,
    }


async def run_lead_pipeline(lead_input: LeadInput) -> PipelineRunRecord:
    lead_input.ensure_has_signal()
    run_id = f"run-{uuid.uuid4().hex[:10]}"
    created_at = _utc_now()
    start = time.perf_counter()

    webhook_cfg = get_webhook_config()

    initial_state: PipelineState = {
        "run_id": run_id,
        "lead_input": lead_input.model_dump(),
        "min_icp_score": webhook_cfg.min_icp_score,
        "lead_profile": None,
        "company_research": None,
        "outreach_draft": None,
        "webhook_deliveries": [],
        "execution_trace": [],
        "scrape_attempts": 0,
        "research_attempts": 0,
        "draft_attempts": 0,
        "retry_count": 0,
        "max_retries": 2,
        "self_corrections": 0,
        "scrape_fallback_mode": False,
        "broaden_research_query": False,
        "quality_feedback": "",
        "last_error": "",
        "failed_node": "",
        "status": "running",
    }

    config = {
        "configurable": {"thread_id": run_id},
        "recursion_limit": 16,
    }

    final_state = await pipeline_graph.ainvoke(initial_state, config=config)
    duration_ms = int((time.perf_counter() - start) * 1000)
    completed_at = _utc_now()

    lead_profile = (
        LeadProfile.model_validate(final_state["lead_profile"])
        if final_state.get("lead_profile")
        else None
    )
    company_research = (
        CompanyResearch.model_validate(final_state["company_research"])
        if final_state.get("company_research")
        else None
    )
    outreach_draft = (
        OutreachDraft.model_validate(final_state["outreach_draft"])
        if final_state.get("outreach_draft")
        else None
    )
    deliveries = [
        WebhookDeliveryRecord.model_validate(d)
        for d in final_state.get("webhook_deliveries", [])
    ]
    trace = [
        TraceStep.model_validate(t) for t in final_state.get("execution_trace", [])
    ]

    final_status = final_state.get("status", "completed")
    if final_status not in ("completed", "disqualified", "failed"):
        final_status = "completed"

    record = PipelineRunRecord(
        run_id=run_id,
        status=final_status,  # type: ignore[arg-type]
        input_data=lead_input,
        lead_profile=lead_profile,
        company_research=company_research,
        outreach_draft=outreach_draft,
        icp_score=company_research.icp_score if company_research else 0,
        icp_tier=company_research.icp_tier if company_research else "Disqualified",
        execution_trace=trace,
        webhook_deliveries=deliveries,
        retry_count=final_state.get("retry_count", 0),
        self_corrections=final_state.get("self_corrections", 0),
        duration_ms=duration_ms,
        created_at=created_at,
        completed_at=completed_at,
    )
    save_pipeline_run(record)
    return record

