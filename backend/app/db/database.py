import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator

from app.core.config import settings
from app.schemas import (
    AnalyticsResponse,
    CompanyResearch,
    LeadInput,
    LeadProfile,
    OutreachDraft,
    PipelineRunRecord,
    TraceStep,
    WebhookConfig,
    WebhookConfigUpdate,
    WebhookDeliveryRecord,
)

DB_PATH: Path = settings.db_path


@contextmanager
def _connect() -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    try:
        yield conn
    finally:
        conn.close()


def init_db() -> None:
    with _connect() as conn:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS pipeline_runs (
                run_id TEXT PRIMARY KEY,
                status TEXT NOT NULL,
                input_json TEXT NOT NULL,
                lead_profile_json TEXT,
                company_research_json TEXT,
                outreach_draft_json TEXT,
                icp_score INTEGER NOT NULL DEFAULT 0,
                icp_tier TEXT NOT NULL DEFAULT 'Warm',
                trace_json TEXT NOT NULL DEFAULT '[]',
                retry_count INTEGER NOT NULL DEFAULT 0,
                self_corrections INTEGER NOT NULL DEFAULT 0,
                duration_ms INTEGER NOT NULL DEFAULT 0,
                created_at TEXT NOT NULL,
                completed_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS webhook_deliveries (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                run_id TEXT NOT NULL,
                target TEXT NOT NULL,
                event_type TEXT NOT NULL,
                status TEXT NOT NULL,
                http_status INTEGER,
                latency_ms INTEGER NOT NULL DEFAULT 0,
                payload_json TEXT NOT NULL DEFAULT '{}',
                response_summary TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS webhook_config (
                id INTEGER PRIMARY KEY CHECK (id = 1),
                hubspot_webhook_url TEXT NOT NULL DEFAULT '',
                slack_webhook_url TEXT NOT NULL DEFAULT '',
                custom_webhook_url TEXT NOT NULL DEFAULT '',
                min_icp_score INTEGER NOT NULL DEFAULT 45,
                updated_at TEXT NOT NULL
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS lead_queue (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                source_name TEXT NOT NULL,
                external_id TEXT NOT NULL DEFAULT '',
                payload_json TEXT NOT NULL,
                status TEXT NOT NULL DEFAULT 'pending',
                run_id TEXT NOT NULL DEFAULT '',
                error_message TEXT NOT NULL DEFAULT '',
                created_at TEXT NOT NULL,
                processed_at TEXT NOT NULL DEFAULT ''
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS processed_external_leads (
                external_key TEXT PRIMARY KEY,
                source_type TEXT NOT NULL,
                processed_at TEXT NOT NULL
            )
            """
        )
        conn.commit()


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def save_pipeline_run(record: PipelineRunRecord) -> None:
    with _connect() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO pipeline_runs (
                run_id, status, input_json, lead_profile_json,
                company_research_json, outreach_draft_json,
                icp_score, icp_tier, trace_json,
                retry_count, self_corrections, duration_ms,
                created_at, completed_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                record.run_id,
                record.status,
                record.input_data.model_dump_json(),
                record.lead_profile.model_dump_json() if record.lead_profile else None,
                record.company_research.model_dump_json()
                if record.company_research
                else None,
                record.outreach_draft.model_dump_json()
                if record.outreach_draft
                else None,
                record.icp_score,
                record.icp_tier,
                json.dumps([t.model_dump() for t in record.execution_trace]),
                record.retry_count,
                record.self_corrections,
                record.duration_ms,
                record.created_at,
                record.completed_at,
            ),
        )
        conn.commit()


def save_webhook_delivery(delivery: WebhookDeliveryRecord) -> WebhookDeliveryRecord:
    created_at = delivery.created_at or _utc_now()
    with _connect() as conn:
        cur = conn.execute(
            """
            INSERT INTO webhook_deliveries (
                run_id, target, event_type, status, http_status,
                latency_ms, payload_json, response_summary, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                delivery.run_id,
                delivery.target,
                delivery.event_type,
                delivery.status,
                delivery.http_status,
                delivery.latency_ms,
                json.dumps(delivery.payload),
                delivery.response_summary,
                created_at,
            ),
        )
        conn.commit()
        delivery_id = cur.lastrowid
    return delivery.model_copy(update={"id": delivery_id, "created_at": created_at})


def _row_to_delivery(row: sqlite3.Row) -> WebhookDeliveryRecord:
    return WebhookDeliveryRecord(
        id=row["id"],
        run_id=row["run_id"],
        target=row["target"],
        event_type=row["event_type"],
        status=row["status"],
        http_status=row["http_status"],
        latency_ms=row["latency_ms"],
        payload=json.loads(row["payload_json"] or "{}"),
        response_summary=row["response_summary"] or "",
        created_at=row["created_at"],
    )


def get_deliveries_for_run(run_id: str) -> list[WebhookDeliveryRecord]:
    with _connect() as conn:
        rows = conn.execute(
            "SELECT * FROM webhook_deliveries WHERE run_id = ? ORDER BY id ASC",
            (run_id,),
        ).fetchall()
    return [_row_to_delivery(r) for r in rows]


def list_webhook_deliveries(limit: int = 50) -> list[WebhookDeliveryRecord]:
    with _connect() as conn:
        rows = conn.execute(
            "SELECT * FROM webhook_deliveries ORDER BY id DESC LIMIT ?",
            (limit,),
        ).fetchall()
    return [_row_to_delivery(r) for r in rows]


def _row_to_run(
    row: sqlite3.Row, deliveries: list[WebhookDeliveryRecord]
) -> PipelineRunRecord:
    return PipelineRunRecord(
        run_id=row["run_id"],
        status=row["status"],
        input_data=LeadInput.model_validate_json(row["input_json"]),
        lead_profile=LeadProfile.model_validate_json(row["lead_profile_json"])
        if row["lead_profile_json"]
        else None,
        company_research=CompanyResearch.model_validate_json(
            row["company_research_json"]
        )
        if row["company_research_json"]
        else None,
        outreach_draft=OutreachDraft.model_validate_json(row["outreach_draft_json"])
        if row["outreach_draft_json"]
        else None,
        icp_score=row["icp_score"],
        icp_tier=row["icp_tier"],
        execution_trace=[
            TraceStep.model_validate(item)
            for item in json.loads(row["trace_json"] or "[]")
        ],
        webhook_deliveries=deliveries,
        retry_count=row["retry_count"],
        self_corrections=row["self_corrections"],
        duration_ms=row["duration_ms"],
        created_at=row["created_at"],
        completed_at=row["completed_at"],
    )


def get_pipeline_run(run_id: str) -> PipelineRunRecord | None:
    with _connect() as conn:
        row = conn.execute(
            "SELECT * FROM pipeline_runs WHERE run_id = ?", (run_id,)
        ).fetchone()
    if row is None:
        return None
    deliveries = get_deliveries_for_run(run_id)
    return _row_to_run(row, deliveries)


def list_pipeline_runs(limit: int = 50) -> list[PipelineRunRecord]:
    with _connect() as conn:
        rows = conn.execute(
            "SELECT * FROM pipeline_runs ORDER BY created_at DESC LIMIT ?", (limit,)
        ).fetchall()
    results: list[PipelineRunRecord] = []
    for row in rows:
        deliveries = get_deliveries_for_run(row["run_id"])
        results.append(_row_to_run(row, deliveries))
    return results


def delete_pipeline_run(run_id: str) -> bool:
    with _connect() as conn:
        conn.execute("DELETE FROM webhook_deliveries WHERE run_id = ?", (run_id,))
        cur = conn.execute("DELETE FROM pipeline_runs WHERE run_id = ?", (run_id,))
        conn.commit()
        return cur.rowcount > 0


def get_webhook_config() -> WebhookConfig:
    with _connect() as conn:
        row = conn.execute("SELECT * FROM webhook_config WHERE id = 1").fetchone()
    if row is None:
        return WebhookConfig(
            hubspot_webhook_url=settings.hubspot_webhook_url,
            hubspot_access_token_set=bool(settings.hubspot_access_token),
            slack_webhook_url=settings.slack_webhook_url,
            custom_webhook_url=settings.custom_webhook_url,
            min_icp_score=settings.min_icp_score,
        )
    return WebhookConfig(
        hubspot_webhook_url=row["hubspot_webhook_url"] or settings.hubspot_webhook_url,
        hubspot_access_token_set=bool(settings.hubspot_access_token),
        slack_webhook_url=row["slack_webhook_url"] or settings.slack_webhook_url,
        custom_webhook_url=row["custom_webhook_url"] or settings.custom_webhook_url,
        min_icp_score=row["min_icp_score"],
    )


def update_webhook_config(payload: WebhookConfigUpdate) -> WebhookConfig:
    with _connect() as conn:
        conn.execute(
            """
            INSERT OR REPLACE INTO webhook_config (
                id, hubspot_webhook_url, slack_webhook_url,
                custom_webhook_url, min_icp_score, updated_at
            ) VALUES (1, ?, ?, ?, ?, ?)
            """,
            (
                payload.hubspot_webhook_url.strip(),
                payload.slack_webhook_url.strip(),
                payload.custom_webhook_url.strip(),
                payload.min_icp_score,
                _utc_now(),
            ),
        )
        conn.commit()
    return get_webhook_config()


def get_analytics() -> AnalyticsResponse:
    with _connect() as conn:
        runs = conn.execute("SELECT * FROM pipeline_runs").fetchall()
        deliveries = conn.execute("SELECT * FROM webhook_deliveries").fetchall()

    total_runs = len(runs)
    tier_counts: dict[str, int] = {"Hot": 0, "Warm": 0, "Nurture": 0, "Disqualified": 0}
    total_score = 0
    total_self_corrections = 0
    runs_with_errors_recovered = 0
    runs_with_retries = 0

    for r in runs:
        tier = r["icp_tier"] or "Warm"
        tier_counts[tier] = tier_counts.get(tier, 0) + 1
        total_score += int(r["icp_score"] or 0)
        sc = int(r["self_corrections"] or 0)
        total_self_corrections += sc
        if int(r["retry_count"] or 0) > 0 or sc > 0:
            runs_with_retries += 1
            if r["status"] in ("completed", "disqualified"):
                runs_with_errors_recovered += 1

    avg_score = round(total_score / total_runs, 1) if total_runs else 0.0
    recovery_rate = (
        round((runs_with_errors_recovered / runs_with_retries) * 100.0, 1)
        if runs_with_retries
        else 100.0
    )

    deliveries_total = len(deliveries)
    deliveries_ok = sum(
        1 for d in deliveries if d["status"] in ("delivered", "simulated")
    )
    webhook_success_rate = (
        round((deliveries_ok / deliveries_total) * 100.0, 1)
        if deliveries_total
        else 100.0
    )

    # Conservative B2B ops benchmark: ~22 minutes of manual scraping, research, scoring & drafting per lead
    estimated_hours_saved = round(total_runs * (22 / 60), 1)
    # €65/hr blended SDR + RevOps fully loaded cost
    estimated_value_eur = int(round(estimated_hours_saved * 65))

    return AnalyticsResponse(
        total_runs=total_runs,
        hot_leads=tier_counts.get("Hot", 0),
        warm_leads=tier_counts.get("Warm", 0),
        nurture_leads=tier_counts.get("Nurture", 0),
        disqualified_leads=tier_counts.get("Disqualified", 0),
        avg_icp_score=avg_score,
        total_self_corrections=total_self_corrections,
        recovery_rate=recovery_rate,
        webhook_deliveries_total=deliveries_total,
        webhook_success_rate=webhook_success_rate,
        estimated_hours_saved=estimated_hours_saved,
        estimated_value_eur=estimated_value_eur,
        tier_breakdown=tier_counts,
    )


# ---------------------------------------------------------------------------
# Persistent Lead Queue & External Deduplication Helpers
# ---------------------------------------------------------------------------


def is_external_lead_seen(external_key: str) -> bool:
    if not external_key:
        return False
    with _connect() as conn:
        row = conn.execute(
            "SELECT 1 FROM processed_external_leads WHERE external_key = ?",
            (external_key,),
        ).fetchone()
    return row is not None


def mark_external_lead_seen(external_key: str, source_type: str) -> None:
    if not external_key:
        return
    with _connect() as conn:
        conn.execute(
            """
            INSERT OR IGNORE INTO processed_external_leads (external_key, source_type, processed_at)
            VALUES (?, ?, ?)
            """,
            (external_key, source_type, _utc_now()),
        )
        conn.commit()


def enqueue_lead(
    lead: LeadInput, source_name: str = "queue", external_id: str = ""
) -> int:
    with _connect() as conn:
        cur = conn.execute(
            """
            INSERT INTO lead_queue (source_name, external_id, payload_json, status, created_at)
            VALUES (?, ?, ?, 'pending', ?)
            """,
            (source_name, external_id, lead.model_dump_json(), _utc_now()),
        )
        conn.commit()
        return int(cur.lastrowid)


def pop_next_queued_lead() -> tuple[int, LeadInput] | None:
    with _connect() as conn:
        row = conn.execute(
            """
            SELECT id, payload_json FROM lead_queue
            WHERE status = 'pending'
            ORDER BY id ASC LIMIT 1
            """
        ).fetchone()
        if row is None:
            return None
        conn.execute(
            "UPDATE lead_queue SET status = 'processing' WHERE id = ?",
            (row["id"],),
        )
        conn.commit()
    return int(row["id"]), LeadInput.model_validate_json(row["payload_json"])


def complete_queued_lead(
    queue_id: int, *, status: str = "completed", run_id: str = "", error: str = ""
) -> None:
    with _connect() as conn:
        conn.execute(
            """
            UPDATE lead_queue
            SET status = ?, run_id = ?, error_message = ?, processed_at = ?
            WHERE id = ?
            """,
            (status, run_id, error, _utc_now(), queue_id),
        )
        conn.commit()


def list_queue_items(limit: int = 50) -> list[dict[str, Any]]:
    with _connect() as conn:
        rows = conn.execute(
            "SELECT * FROM lead_queue ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    items: list[dict[str, Any]] = []
    for r in rows:
        payload = json.loads(r["payload_json"] or "{}")
        items.append(
            {
                "id": r["id"],
                "source_name": r["source_name"],
                "company_name": payload.get("company_name") or payload.get("company_url") or "Lead",
                "contact_name": payload.get("contact_name") or "",
                "contact_email": payload.get("contact_email") or "",
                "status": r["status"],
                "run_id": r["run_id"],
                "error_message": r["error_message"],
                "created_at": r["created_at"],
                "processed_at": r["processed_at"],
            }
        )
    return items


def count_pending_queue() -> int:
    with _connect() as conn:
        row = conn.execute(
            "SELECT COUNT(*) AS cnt FROM lead_queue WHERE status = 'pending'"
        ).fetchone()
    return int(row["cnt"]) if row else 0
