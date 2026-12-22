from fastapi import APIRouter

from app.core.config import settings
from app.db.database import get_webhook_config

router = APIRouter(tags=["health"])


@router.get("/health")
def health_check():
    webhook_cfg = get_webhook_config()
    search_provider = (
        "tavily"
        if settings.tavily_api_key
        else "serper"
        if settings.serper_api_key
        else "duckduckgo+fallback"
    )
    return {
        "status": "ok",
        "version": settings.app_version,
        "engine": "langgraph-multi-agent",
        "llm_provider": "gemini" if settings.gemini_api_key else "deterministic-fallback",
        "llm_model": settings.gemini_model,
        "gemini_configured": bool(settings.gemini_api_key),
        "search_provider": search_provider,
        "hubspot_live": bool(
            settings.hubspot_access_token or webhook_cfg.hubspot_webhook_url
        ),
        "slack_live": bool(webhook_cfg.slack_webhook_url),
    }
