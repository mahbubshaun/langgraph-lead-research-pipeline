import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parents[2]
load_dotenv(BASE_DIR / ".env")


def _parse_origins(raw: str) -> list[str]:
    return [origin.strip() for origin in raw.split(",") if origin.strip()]


@dataclass(frozen=True)
class Settings:
    app_title: str = "LeadFlow AI — Autonomous LangGraph Multi-Agent Pipeline"
    app_version: str = "4.0.0"
    gemini_api_key: str = field(
        default_factory=lambda: (
            os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY") or ""
        ).strip()
    )
    gemini_model: str = field(
        default_factory=lambda: os.getenv("GEMINI_MODEL", "gemini-2.5-flash").strip()
    )
    tavily_api_key: str = field(
        default_factory=lambda: os.getenv("TAVILY_API_KEY", "").strip()
    )
    serper_api_key: str = field(
        default_factory=lambda: os.getenv("SERPER_API_KEY", "").strip()
    )
    hubspot_access_token: str = field(
        default_factory=lambda: os.getenv("HUBSPOT_ACCESS_TOKEN", "").strip()
    )
    hubspot_webhook_url: str = field(
        default_factory=lambda: os.getenv("HUBSPOT_WEBHOOK_URL", "").strip()
    )
    slack_webhook_url: str = field(
        default_factory=lambda: os.getenv("SLACK_WEBHOOK_URL", "").strip()
    )
    custom_webhook_url: str = field(
        default_factory=lambda: os.getenv("CUSTOM_WEBHOOK_URL", "").strip()
    )
    webhook_secret: str = field(
        default_factory=lambda: os.getenv(
            "WEBHOOK_SECRET", "leadflow-demo-secret"
        ).strip()
    )
    min_icp_score: int = field(
        default_factory=lambda: int(os.getenv("MIN_ICP_SCORE", "45"))
    )
    allowed_origins: list[str] = field(
        default_factory=lambda: _parse_origins(
            os.getenv(
                "ALLOWED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173"
            )
        )
    )
    db_path: Path = field(default_factory=lambda: BASE_DIR / "pipeline.db")


settings = Settings()
