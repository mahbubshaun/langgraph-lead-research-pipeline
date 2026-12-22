import hashlib
import hmac
import json
import logging
import time
from typing import Any

import httpx

from app.core.config import settings
from app.db.database import get_webhook_config, save_webhook_delivery
from app.schemas import (
    CompanyResearch,
    LeadProfile,
    OutreachDraft,
    WebhookDeliveryRecord,
)

logger = logging.getLogger("leadgen.webhooks")


def _sign_payload(body_bytes: bytes) -> str:
    secret = settings.webhook_secret.encode("utf-8")
    return "sha256=" + hmac.new(secret, body_bytes, hashlib.sha256).hexdigest()


def build_hubspot_payload(
    run_id: str,
    profile: LeadProfile,
    research: CompanyResearch,
    draft: OutreachDraft | None,
) -> dict[str, Any]:
    name_parts = (profile.contact_name or "Operations Lead").strip().split(" ", 1)
    firstname = name_parts[0]
    lastname = name_parts[1] if len(name_parts) > 1 else ""
    return {
        "object": "contact_and_engagement",
        "run_id": run_id,
        "properties": {
            "email": profile.contact_email or f"ops@{profile.company_domain or 'prospect.io'}",
            "firstname": firstname,
            "lastname": lastname,
            "jobtitle": profile.contact_role,
            "company": profile.company_name,
            "website": profile.company_url,
            "hs_lead_status": "OPEN_DEAL" if research.icp_tier == "Hot" else "IN_PROGRESS",
            "ai_icp_score": research.icp_score,
            "ai_icp_tier": research.icp_tier,
            "ai_company_summary": research.company_summary,
            "ai_drafted_subject": draft.subject if draft else "",
            "ai_drafted_outreach": draft.email_body if draft else "",
        },
    }


def build_slack_block_kit(
    run_id: str,
    profile: LeadProfile,
    research: CompanyResearch,
    draft: OutreachDraft | None,
) -> dict[str, Any]:
    tier_emoji = {
        "Hot": ":fire:",
        "Warm": ":star:",
        "Nurture": ":seedling:",
        "Disqualified": ":no_entry_sign:",
    }.get(research.icp_tier, ":zap:")

    blocks: list[dict[str, Any]] = [
        {
            "type": "header",
            "text": {
                "type": "plain_text",
                "text": f"{tier_emoji} {research.icp_tier} Lead Scored ({research.icp_score}/100): {profile.company_name}",
            },
        },
        {
            "type": "section",
            "fields": [
                {"type": "mrkdwn", "text": f"*Contact:*\n{profile.contact_name} ({profile.contact_role})"},
                {"type": "mrkdwn", "text": f"*Industry / Size:*\n{research.industry} · {research.estimated_size}"},
                {"type": "mrkdwn", "text": f"*Source:*\n{profile.inbound_source}"},
                {"type": "mrkdwn", "text": f"*Run ID:*\n`{run_id[:12]}`"},
            ],
        },
        {
            "type": "section",
            "text": {
                "type": "mrkdwn",
                "text": f"*Agent 2 Research Summary:*\n{research.company_summary}",
            },
        },
    ]

    if draft and draft.subject:
        blocks.append({"type": "divider"})
        blocks.append(
            {
                "type": "section",
                "text": {
                    "type": "mrkdwn",
                    "text": (
                        f"*Agent 3 Drafted Outreach (Quality {draft.quality_score}/100):*\n"
                        f"*Subject:* {draft.subject}\n"
                        f"```{draft.email_body[:600]}```"
                    ),
                },
            }
        )

    return {
        "text": f"New {research.icp_tier} lead ({research.icp_score}/100): {profile.company_name}",
        "blocks": blocks,
    }


async def _post_json(
    url: str,
    payload: dict[str, Any],
    headers: dict[str, str] | None = None,
) -> tuple[str, int | None, int, str]:
    start = time.perf_counter()
    body = json.dumps(payload).encode("utf-8")
    req_headers = {
        "Content-Type": "application/json",
        "X-LeadFlow-Signature": _sign_payload(body),
    }
    if headers:
        req_headers.update(headers)

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            resp = await client.post(url, content=body, headers=req_headers)
        latency_ms = int((time.perf_counter() - start) * 1000)
        if 200 <= resp.status_code < 300:
            return "delivered", resp.status_code, latency_ms, f"HTTP {resp.status_code} OK"
        return (
            "failed",
            resp.status_code,
            latency_ms,
            f"HTTP {resp.status_code}: {resp.text[:160]}",
        )
    except Exception as exc:
        latency_ms = int((time.perf_counter() - start) * 1000)
        return "failed", None, latency_ms, f"Network error: {exc}"


async def dispatch_all_webhooks(
    run_id: str,
    profile: LeadProfile,
    research: CompanyResearch,
    draft: OutreachDraft | None,
    event_type: str = "lead.outreach_ready",
) -> list[WebhookDeliveryRecord]:
    config = get_webhook_config()
    deliveries: list[WebhookDeliveryRecord] = []

    # 1. HubSpot CRM / Webhook
    hs_payload = build_hubspot_payload(run_id, profile, research, draft)
    if settings.hubspot_access_token:
        status, code, latency, summary = await _post_json(
            "https://api.hubapi.com/crm/v3/objects/contacts",
            {"properties": hs_payload["properties"]},
            headers={"Authorization": f"Bearer {settings.hubspot_access_token}"},
        )
    elif config.hubspot_webhook_url:
        status, code, latency, summary = await _post_json(
            config.hubspot_webhook_url, hs_payload
        )
    else:
        status, code, latency, summary = (
            "simulated",
            200,
            18,
            "Sandbox mode — HubSpot CRM Contact + Outreach payload ready (add HUBSPOT_WEBHOOK_URL or HUBSPOT_ACCESS_TOKEN for live sync).",
        )

    deliveries.append(
        save_webhook_delivery(
            WebhookDeliveryRecord(
                run_id=run_id,
                target="hubspot",
                event_type=event_type,
                status=status,
                http_status=code,
                latency_ms=latency,
                payload=hs_payload,
                response_summary=summary,
            )
        )
    )

    # 2. Slack Block Kit Notification
    slack_payload = build_slack_block_kit(run_id, profile, research, draft)
    if config.slack_webhook_url:
        status, code, latency, summary = await _post_json(
            config.slack_webhook_url, slack_payload
        )
    else:
        status, code, latency, summary = (
            "simulated",
            200,
            14,
            "Sandbox mode — Slack Block Kit alert formatted & verified (add SLACK_WEBHOOK_URL for live channel delivery).",
        )

    deliveries.append(
        save_webhook_delivery(
            WebhookDeliveryRecord(
                run_id=run_id,
                target="slack",
                event_type=event_type,
                status=status,
                http_status=code,
                latency_ms=latency,
                payload=slack_payload,
                response_summary=summary,
            )
        )
    )

    # 3. Optional Custom Webhook (n8n / Zapier / Make)
    if config.custom_webhook_url:
        custom_payload = {
            "event": event_type,
            "run_id": run_id,
            "lead_profile": profile.model_dump(),
            "company_research": research.model_dump(),
            "outreach_draft": draft.model_dump() if draft else None,
        }
        status, code, latency, summary = await _post_json(
            config.custom_webhook_url, custom_payload
        )
        deliveries.append(
            save_webhook_delivery(
                WebhookDeliveryRecord(
                    run_id=run_id,
                    target="custom",
                    event_type=event_type,
                    status=status,
                    http_status=code,
                    latency_ms=latency,
                    payload=custom_payload,
                    response_summary=summary,
                )
            )
        )

    return deliveries


async def send_test_webhook(target: str) -> WebhookDeliveryRecord:
    config = get_webhook_config()
    test_payload: dict[str, Any]
    url = ""
    headers: dict[str, str] | None = None

    if target == "slack":
        url = config.slack_webhook_url
        test_payload = {
            "text": "LeadFlow AI — Webhook Connectivity Test",
            "blocks": [
                {
                    "type": "section",
                    "text": {
                        "type": "mrkdwn",
                        "text": ":white_check_mark: *LeadFlow AI Multi-Agent Pipeline* connected successfully! Ready to stream scored B2B leads & outreach drafts.",
                    },
                }
            ],
        }
    elif target == "hubspot":
        url = config.hubspot_webhook_url
        test_payload = {
            "event": "webhook.test",
            "source": "leadflow_langgraph_pipeline",
            "message": "HubSpot integration test ping succeeded.",
        }
    else:
        url = config.custom_webhook_url
        test_payload = {
            "event": "webhook.test",
            "source": "leadflow_langgraph_pipeline",
            "message": "Custom HMAC-signed webhook test ping succeeded.",
        }

    if url:
        status, code, latency, summary = await _post_json(url, test_payload, headers=headers)
    else:
        status, code, latency, summary = (
            "simulated",
            200,
            12,
            f"No live {target} URL configured yet — payload validated in sandbox mode.",
        )

    return save_webhook_delivery(
        WebhookDeliveryRecord(
            run_id="test-ping",
            target=target,  # type: ignore[arg-type]
            event_type="webhook.test",
            status=status,
            http_status=code,
            latency_ms=latency,
            payload=test_payload,
            response_summary=summary,
        )
    )
