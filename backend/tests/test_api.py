import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from fastapi.testclient import TestClient

from app.db import database
from app.main import create_app
from app.schemas import SearchSource
from app.services import workflow_graph


async def _mock_web_search(profile, *, broadened=False):
    return (
        [
            SearchSource(
                title=f"{profile.company_name} — B2B Platform",
                url=profile.company_url or "https://example.com",
                snippet=f"{profile.company_name} scales B2B SaaS workflows with HubSpot and Slack.",
                provider="mock_search",
            )
        ],
        "mock_search",
    )


class MultiAgentPipelineTests(unittest.TestCase):
    def setUp(self):
        self._tmp_dir = tempfile.TemporaryDirectory()
        self._original_db_path = database.DB_PATH
        database.DB_PATH = Path(self._tmp_dir.name) / "test_pipeline.db"
        self.app = create_app()
        self._client_cm = TestClient(self.app)
        self.client = self._client_cm.__enter__()

        # Keep tests fast, deterministic, and offline-safe
        self._llm_patch = patch.object(workflow_graph, "base_llm", None)
        self._search_patch = patch.object(
            workflow_graph, "search_company_web", side_effect=_mock_web_search
        )
        self._llm_patch.start()
        self._search_patch.start()

    def tearDown(self):
        self._search_patch.stop()
        self._llm_patch.stop()
        self._client_cm.__exit__(None, None, None)
        database.DB_PATH = self._original_db_path
        self._tmp_dir.cleanup()

    def test_health_and_graph_topology(self):
        res = self.client.get("/health")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.json()["engine"], "langgraph-multi-agent")

        graph_res = self.client.get("/api/pipeline/graph")
        self.assertEqual(graph_res.status_code, 200)
        body = graph_res.json()
        node_ids = {n["id"] for n in body["nodes"]}
        self.assertIn("scraper_agent", node_ids)
        self.assertIn("research_agent", node_ids)
        self.assertIn("outreach_agent", node_ids)
        self.assertIn("quality_check", node_ids)
        self.assertIn("error_handler", node_ids)
        self.assertIn("webhook_dispatcher", node_ids)
        self.assertTrue(any(e["type"] == "cyclic" for e in body["edges"]))

    def test_validation_rejects_empty_lead(self):
        res = self.client.post("/api/pipeline/run", json={})
        self.assertEqual(res.status_code, 422)

    def test_full_happy_path_multi_agent_pipeline(self):
        res = self.client.post(
            "/api/pipeline/run",
            json={
                "contact_name": "Elena Vance",
                "contact_email": "elena@vantageops.io",
                "contact_role": "VP of Operations",
                "company_name": "VantageOps",
                "company_url": "",
                "inbound_source": "Pricing Page Demo Form",
                "inbound_message": "Our SDRs spend 20 hours a week manually researching inbound B2B SaaS leads and updating HubSpot & Slack.",
            },
        )
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data["status"], "completed")
        self.assertGreaterEqual(data["icp_score"], 75)
        self.assertIsNotNone(data["outreach_draft"])
        self.assertGreaterEqual(data["outreach_draft"]["quality_score"], 75)

        nodes = [step["node"] for step in data["execution_trace"]]
        self.assertEqual(
            nodes,
            [
                "scraper_agent",
                "research_agent",
                "outreach_agent",
                "quality_check",
                "webhook_dispatcher",
            ],
        )
        targets = {d["target"] for d in data["webhook_deliveries"]}
        self.assertEqual(targets, {"hubspot", "slack"})

    def test_self_correction_loop_on_scrape_timeout(self):
        res = self.client.post(
            "/api/pipeline/run",
            json={
                "contact_name": "Marcus Chen",
                "contact_email": "marcus@finscale.io",
                "contact_role": "Co-Founder",
                "company_name": "FinScale",
                "inbound_message": "Looking to automate manual lead qualification into HubSpot.",
                "simulate_error": "scrape_timeout",
            },
        )
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data["status"], "completed")
        self.assertGreaterEqual(data["retry_count"], 1)
        self.assertGreaterEqual(data["self_corrections"], 1)

        nodes = [step["node"] for step in data["execution_trace"]]
        self.assertEqual(nodes[:3], ["scraper_agent", "error_handler", "scraper_agent"])
        self.assertEqual(data["lead_profile"]["scrape_method"], "payload_enrichment_fallback")

    def test_cyclic_routing_on_low_research_confidence(self):
        res = self.client.post(
            "/api/pipeline/run",
            json={
                "contact_name": "Claire Dupont",
                "contact_email": "claire@logiflow.eu",
                "contact_role": "Head of RevOps",
                "company_name": "LogiFlow EU",
                "inbound_message": "Need automated research and Slack outreach drafts for inbound B2B leads.",
                "simulate_error": "low_research_confidence",
            },
        )
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data["status"], "completed")
        self.assertGreaterEqual(data["self_corrections"], 1)

        research_steps = [
            s for s in data["execution_trace"] if s["node"] == "research_agent"
        ]
        self.assertEqual(len(research_steps), 2)
        self.assertEqual(research_steps[0]["status"], "retried")
        self.assertEqual(research_steps[1]["status"], "recovered")

    def test_quality_gate_cyclic_rewrite_loop(self):
        res = self.client.post(
            "/api/pipeline/run",
            json={
                "contact_name": "Jonas Weber",
                "contact_email": "jonas@cloudgrid.de",
                "contact_role": "Founder",
                "company_name": "CloudGrid",
                "inbound_message": "Want to replace manual outbound research with an AI agent workflow.",
                "simulate_error": "generic_outreach_draft",
            },
        )
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data["status"], "completed")
        self.assertGreaterEqual(data["self_corrections"], 1)
        self.assertGreaterEqual(data["outreach_draft"]["quality_score"], 80)

        outreach_steps = [
            s for s in data["execution_trace"] if s["node"] == "outreach_agent"
        ]
        qc_steps = [s for s in data["execution_trace"] if s["node"] == "quality_check"]
        self.assertEqual(len(outreach_steps), 2)
        self.assertEqual(len(qc_steps), 2)
        self.assertEqual(qc_steps[0]["status"], "retried")
        self.assertEqual(qc_steps[1]["status"], "completed")

    def test_disqualified_lead_skips_outreach_agent(self):
        res = self.client.post(
            "/api/pipeline/run",
            json={
                "contact_name": "Alex Student",
                "contact_email": "alex@gmail.com",
                "contact_role": "Student",
                "company_name": "Personal Blog",
                "inbound_message": "Just browsing for a free template for my homework project, no budget.",
            },
        )
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertEqual(data["status"], "disqualified")
        self.assertEqual(data["icp_tier"], "Disqualified")
        self.assertIsNone(data["outreach_draft"])
        nodes = [step["node"] for step in data["execution_trace"]]
        self.assertNotIn("outreach_agent", nodes)
        self.assertIn("webhook_dispatcher", nodes)

    def test_inbound_webhook_config_analytics_and_delete(self):
        # Update webhook config
        cfg_res = self.client.put(
            "/api/webhooks/config",
            json={
                "hubspot_webhook_url": "",
                "slack_webhook_url": "",
                "custom_webhook_url": "",
                "min_icp_score": 45,
            },
        )
        self.assertEqual(cfg_res.status_code, 200)

        # Trigger via inbound webhook
        wh_res = self.client.post(
            "/api/webhooks/inbound",
            json={
                "source": "Typeform Inbound",
                "name": "Sofia Lindqvist",
                "email": "sofia@nordicpay.io",
                "role": "COO",
                "company": "NordicPay",
                "message": "Automating B2B lead enrichment and HubSpot sync.",
            },
        )
        self.assertEqual(wh_res.status_code, 200)
        run_id = wh_res.json()["run_id"]

        # Test ping
        ping = self.client.post("/api/webhooks/test", json={"target": "slack"})
        self.assertEqual(ping.status_code, 200)
        self.assertEqual(ping.json()["target"], "slack")

        # Analytics
        analytics = self.client.get("/api/analytics")
        self.assertEqual(analytics.status_code, 200)
        self.assertEqual(analytics.json()["total_runs"], 1)

        # Delete run
        del_res = self.client.delete(f"/api/pipeline/runs/{run_id}")
        self.assertEqual(del_res.status_code, 200)

    def test_autopilot_csv_queue_and_autonomous_execution(self):
        import time

        status_res = self.client.get("/api/autopilot/status")
        self.assertEqual(status_res.status_code, 200)
        self.assertFalse(status_res.json()["enabled"])

        # Upload real CSV leads — auto-enqueues into SQLite lead_queue & starts Autopilot
        csv_payload = (
            "company_name,company_url,contact_name,contact_email,contact_role,inbound_message\n"
            "Linear,https://linear.app,Karri Saarinen,karri@linear.app,CEO,Automating inbound B2B lead enrichment into HubSpot and Slack\n"
        )
        up_res = self.client.post(
            "/api/autopilot/upload-csv",
            json={"csv_text": csv_payload, "source_name": "Test CSV", "auto_start": True},
        )
        self.assertEqual(up_res.status_code, 200)
        self.assertEqual(up_res.json()["rows_enqueued"], 1)

        # Wait briefly for the background worker to drain the queued lead
        deadline = time.monotonic() + 8.0
        completed = False
        while time.monotonic() < deadline:
            cur = self.client.get("/api/autopilot/status").json()
            if cur["last_run_id"] is not None:
                completed = True
                break
            time.sleep(0.15)

        # Turn Autopilot OFF cleanly
        off_res = self.client.post("/api/autopilot/toggle", json={"enabled": False})
        self.assertEqual(off_res.status_code, 200)
        self.assertFalse(off_res.json()["enabled"])

        self.assertTrue(completed, "Autopilot worker did not drain queued CSV lead within timeout")
        runs = self.client.get("/api/pipeline/runs").json()
        self.assertGreaterEqual(len(runs), 1)
        self.assertEqual(runs[0]["lead_profile"]["company_name"], "Linear")
        self.assertEqual(runs[0]["lead_profile"]["inbound_source"], "Test CSV")


if __name__ == "__main__":
    unittest.main()
