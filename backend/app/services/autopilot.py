import asyncio
import logging
import time
from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field

from app.db.database import (
    complete_queued_lead,
    count_pending_queue,
    pop_next_queued_lead,
)
from app.schemas import LeadInput
from app.services.datasources import (
    fetch_next_from_google_sheet,
    fetch_next_from_hubspot,
    fetch_next_from_live_web_feed,
)
from app.services.workflow_graph import run_lead_pipeline

logger = logging.getLogger("leadgen.autopilot")

DataSourceType = Literal["live_web_feed", "google_sheets", "hubspot", "queue"]


class AutopilotStatus(BaseModel):
    enabled: bool = False
    source_type: DataSourceType = "live_web_feed"
    source_url: str = ""
    interval_seconds: int = 15
    runs_completed: int = 0
    pending_queue_count: int = 0
    currently_processing: bool = False
    current_lead_label: str = ""
    last_source_message: str = "Ready — select a real data source and enable Autopilot."
    last_run_id: str | None = None
    last_run_at: str | None = None
    next_run_in_seconds: int | None = None


class AutopilotConfigRequest(BaseModel):
    enabled: bool
    source_type: DataSourceType | None = None
    source_url: str | None = Field(default=None, max_length=600)
    interval_seconds: int | None = Field(default=None, ge=5, le=300)


class AutopilotController:
    def __init__(self) -> None:
        self.enabled: bool = False
        self.source_type: DataSourceType = "live_web_feed"
        self.source_url: str = ""
        self.interval_seconds: int = 15
        self.runs_completed: int = 0
        self.currently_processing: bool = False
        self.current_lead_label: str = ""
        self.last_source_message: str = (
            "Ready — connected to Live Startup Feed (Show HN) by default."
        )
        self.last_run_id: str | None = None
        self.last_run_at: str | None = None
        self._next_run_ts: float | None = None
        self._task: asyncio.Task | None = None
        self._wake_event: asyncio.Event | None = None

    def start(self) -> None:
        if self._task is not None and not self._task.done():
            return
        self._wake_event = asyncio.Event()
        self._task = asyncio.create_task(self._worker_loop(), name="leadflow-autopilot")
        logger.info("Autopilot real-datasource worker started (standby).")

    async def stop(self) -> None:
        self.enabled = False
        self._next_run_ts = None
        if self._task is not None:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None
        logger.info("Autopilot worker stopped.")

    def configure(self, req: AutopilotConfigRequest) -> AutopilotStatus:
        was_enabled = self.enabled
        self.enabled = req.enabled
        if req.source_type is not None:
            self.source_type = req.source_type
        if req.source_url is not None:
            self.source_url = req.source_url.strip()
        if req.interval_seconds is not None:
            self.interval_seconds = req.interval_seconds

        if self.enabled and not was_enabled:
            self._next_run_ts = time.monotonic()
        elif not self.enabled:
            self._next_run_ts = None
        elif self._next_run_ts is not None:
            max_next = time.monotonic() + self.interval_seconds
            if self._next_run_ts > max_next:
                self._next_run_ts = max_next

        if self._wake_event is not None:
            self._wake_event.set()

        return self.get_status()

    def wake(self) -> None:
        """Wake worker immediately when new leads are uploaded or queued."""
        if self.enabled:
            self._next_run_ts = time.monotonic()
            if self._wake_event is not None:
                self._wake_event.set()

    def get_status(self) -> AutopilotStatus:
        next_in: int | None = None
        if self.enabled and not self.currently_processing and self._next_run_ts is not None:
            next_in = max(0, int(round(self._next_run_ts - time.monotonic())))
        return AutopilotStatus(
            enabled=self.enabled,
            source_type=self.source_type,
            source_url=self.source_url,
            interval_seconds=self.interval_seconds,
            runs_completed=self.runs_completed,
            pending_queue_count=count_pending_queue(),
            currently_processing=self.currently_processing,
            current_lead_label=self.current_lead_label,
            last_source_message=self.last_source_message,
            last_run_id=self.last_run_id,
            last_run_at=self.last_run_at,
            next_run_in_seconds=next_in,
        )

    async def _acquire_next_lead(self) -> tuple[LeadInput | None, int | None, str]:
        """Pull the next real lead from the configured datasource.
        Returns (lead_input, queue_id_if_from_queue, status_message).
        """
        if self.source_type == "queue":
            queued = pop_next_queued_lead()
            if queued is None:
                return None, None, "Queue empty — upload a CSV or send an inbound webhook."
            q_id, lead = queued
            return lead, q_id, f"Pulled queued lead #{q_id} ({lead.company_name or lead.contact_email})."

        if self.source_type == "google_sheets":
            lead, msg = await fetch_next_from_google_sheet(self.source_url)
            return lead, None, msg

        if self.source_type == "hubspot":
            lead, msg = await fetch_next_from_hubspot()
            return lead, None, msg

        # Default: live_web_feed (real Hacker News Show HN startup launches or custom RSS)
        lead, msg = await fetch_next_from_live_web_feed(self.source_url)
        return lead, None, msg

    async def _worker_loop(self) -> None:
        while True:
            try:
                if not self.enabled:
                    if self._wake_event is not None:
                        self._wake_event.clear()
                        await self._wake_event.wait()
                    else:
                        await asyncio.sleep(0.5)
                    continue

                now = time.monotonic()
                if self._next_run_ts is None:
                    self._next_run_ts = now

                wait_s = self._next_run_ts - now
                if wait_s > 0:
                    if self._wake_event is not None:
                        self._wake_event.clear()
                        try:
                            await asyncio.wait_for(self._wake_event.wait(), timeout=wait_s)
                        except asyncio.TimeoutError:
                            pass
                    else:
                        await asyncio.sleep(wait_s)
                    continue

                queue_id: int | None = None
                try:
                    lead, queue_id, source_msg = await self._acquire_next_lead()
                    self.last_source_message = source_msg
                except Exception as fetch_exc:
                    self.last_source_message = f"Source fetch error ({self.source_type}): {fetch_exc}"
                    logger.warning("Datasource fetch error: %s", fetch_exc)
                    lead = None

                if lead is not None:
                    self.currently_processing = True
                    self.current_lead_label = (
                        f"{lead.company_name or lead.company_url} ({lead.contact_name or 'Lead'})"
                    )
                    try:
                        record = await run_lead_pipeline(lead)
                        self.runs_completed += 1
                        self.last_run_id = record.run_id
                        self.last_run_at = datetime.now(timezone.utc).isoformat()
                        if queue_id is not None:
                            complete_queued_lead(
                                queue_id, status="completed", run_id=record.run_id
                            )
                        logger.info(
                            "Autopilot [%s] completed %s (%s, ICP %d)",
                            self.source_type,
                            record.run_id,
                            lead.company_name,
                            record.icp_score,
                        )
                    except Exception as run_exc:
                        self.last_source_message = f"Pipeline error: {run_exc}"
                        if queue_id is not None:
                            complete_queued_lead(
                                queue_id, status="failed", error=str(run_exc)
                            )
                        logger.warning("Autopilot run failed: %s", run_exc)
                    finally:
                        self.currently_processing = False
                        self.current_lead_label = ""

                if self.enabled:
                    self._next_run_ts = time.monotonic() + self.interval_seconds
                else:
                    self._next_run_ts = None

            except asyncio.CancelledError:
                raise
            except Exception as exc:
                logger.exception("Unexpected error in autopilot loop: %s", exc)
                await asyncio.sleep(2.0)


autopilot = AutopilotController()
