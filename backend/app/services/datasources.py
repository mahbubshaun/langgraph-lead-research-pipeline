import csv
import hashlib
import io
import logging
import re
import xml.etree.ElementTree as ET
from urllib.parse import urlparse

import httpx

from app.core.config import settings
from app.db.database import (
    enqueue_lead,
    is_external_lead_seen,
    mark_external_lead_seen,
)
from app.schemas import LeadInput

logger = logging.getLogger("leadgen.datasources")

HN_SHOW_API = "https://hn.algolia.com/api/v1/search_by_date?tags=show_hn&hitsPerPage=30"


def _normalize_google_sheet_url(url: str) -> str:
    """Convert a standard Google Sheets /edit URL into its direct CSV export URL."""
    cleaned = url.strip()
    match = re.search(r"docs\.google\.com/spreadsheets/d/([a-zA-Z0-9_-]+)", cleaned)
    if match and "export?format=csv" not in cleaned and "pub?output=csv" not in cleaned:
        sheet_id = match.group(1)
        gid_match = re.search(r"gid=(\d+)", cleaned)
        gid_part = f"&gid={gid_match.group(1)}" if gid_match else ""
        return f"https://docs.google.com/spreadsheets/d/{sheet_id}/export?format=csv{gid_part}"
    return cleaned


def _row_to_lead_input(row: dict[str, str], source_label: str) -> LeadInput | None:
    norm = {(k or "").strip().lower().replace(" ", "_"): (v or "").strip() for k, v in row.items()}

    company = (
        norm.get("company_name")
        or norm.get("company")
        or norm.get("organization")
        or norm.get("account")
        or ""
    )
    url = (
        norm.get("company_url")
        or norm.get("website")
        or norm.get("url")
        or norm.get("domain")
        or ""
    )
    email = norm.get("contact_email") or norm.get("email") or norm.get("work_email") or ""
    name = (
        norm.get("contact_name")
        or norm.get("name")
        or f"{norm.get('first_name', '')} {norm.get('last_name', '')}".strip()
        or ""
    )
    role = norm.get("contact_role") or norm.get("role") or norm.get("title") or norm.get("job_title") or ""
    message = (
        norm.get("inbound_message")
        or norm.get("message")
        or norm.get("notes")
        or norm.get("description")
        or ""
    )

    if not any([company, url, email, message]):
        return None

    return LeadInput(
        contact_name=name,
        contact_email=email,
        contact_role=role,
        company_name=company,
        company_url=url,
        inbound_source=source_label,
        inbound_message=message,
    )


def parse_and_enqueue_csv(csv_text: str, source_name: str = "CSV Upload") -> int:
    """Parse raw CSV text and enqueue all valid rows into SQLite lead_queue."""
    reader = csv.DictReader(io.StringIO(csv_text.strip()))
    added = 0
    for row in reader:
        lead = _row_to_lead_input(row, source_label=source_name)
        if lead is None:
            continue
        enqueue_lead(lead, source_name=source_name)
        added += 1
    return added


async def fetch_next_from_google_sheet(csv_url: str) -> tuple[LeadInput | None, str]:
    """Fetch a live published Google Sheet (or remote CSV) and return the next unseen lead."""
    if not csv_url.strip():
        return None, "Provide a published Google Sheet URL or CSV URL first."

    export_url = _normalize_google_sheet_url(csv_url)
    async with httpx.AsyncClient(timeout=12.0, follow_redirects=True) as client:
        resp = await client.get(export_url)
        resp.raise_for_status()
        text = resp.text

    reader = csv.DictReader(io.StringIO(text.strip()))
    total_rows = 0
    for idx, row in enumerate(reader):
        lead = _row_to_lead_input(row, source_label="Google Sheets Live Sync")
        if lead is None:
            continue
        total_rows += 1
        fingerprint = hashlib.sha256(
            f"{export_url}:{lead.contact_email}:{lead.company_name}:{lead.company_url}:{idx}".encode("utf-8")
        ).hexdigest()[:24]
        ext_key = f"gsheet:{fingerprint}"
        if is_external_lead_seen(ext_key):
            continue
        mark_external_lead_seen(ext_key, "google_sheets")
        return lead, f"Fetched row #{idx + 1} from Google Sheet ({total_rows} scanned)."

    return None, f"All {total_rows} rows in the Google Sheet have already been processed."


async def fetch_next_from_hubspot(access_token: str | None = None) -> tuple[LeadInput | None, str]:
    """Poll real HubSpot CRM Contacts API for the next unenriched contact."""
    token = (access_token or settings.hubspot_access_token or "").strip()
    if not token:
        return None, "HUBSPOT_ACCESS_TOKEN is not configured in backend/.env."

    async with httpx.AsyncClient(timeout=12.0) as client:
        resp = await client.get(
            "https://api.hubapi.com/crm/v3/objects/contacts",
            params={
                "limit": 25,
                "properties": "firstname,lastname,email,jobtitle,company,website",
            },
            headers={"Authorization": f"Bearer {token}"},
        )
        resp.raise_for_status()
        data = resp.json()

    results = data.get("results", [])
    for item in results:
        cid = str(item.get("id", ""))
        ext_key = f"hubspot:{cid}"
        if not cid or is_external_lead_seen(ext_key):
            continue
        props = item.get("properties") or {}
        full_name = f"{props.get('firstname') or ''} {props.get('lastname') or ''}".strip()
        lead = LeadInput(
            contact_name=full_name or "HubSpot Contact",
            contact_email=props.get("email") or "",
            contact_role=props.get("jobtitle") or "",
            company_name=props.get("company") or "",
            company_url=props.get("website") or "",
            inbound_source="HubSpot CRM Live Poller",
            inbound_message=f"Auto-ingested from HubSpot CRM contact #{cid} for AI research & outreach drafting.",
        )
        try:
            lead.ensure_has_signal()
        except ValueError:
            continue
        mark_external_lead_seen(ext_key, "hubspot")
        return lead, f"Fetched live HubSpot contact #{cid} ({lead.company_name or lead.contact_email})."

    return None, f"All {len(results)} recent HubSpot contacts have already been processed."


def _clean_show_hn_title(title: str) -> tuple[str, str]:
    cleaned = re.sub(r"^Show HN:\s*", "", title, flags=re.IGNORECASE).strip()
    parts = re.split(r"\s*[–—\-:|]\s*", cleaned, maxsplit=1)
    company = parts[0].strip()[:60]
    pitch = parts[1].strip() if len(parts) > 1 else cleaned
    return company or "Startup Launch", pitch


async def _fetch_from_rss(feed_url: str) -> tuple[LeadInput | None, str]:
    async with httpx.AsyncClient(timeout=12.0, follow_redirects=True) as client:
        resp = await client.get(feed_url, headers={"User-Agent": "LeadFlowBot/1.0"})
        resp.raise_for_status()
        xml_text = resp.text

    root = ET.fromstring(xml_text)
    items = root.findall(".//item") or root.findall(".//{http://www.w3.org/2005/Atom}entry")
    for item in items[:30]:
        title = (
            item.findtext("title")
            or item.findtext("{http://www.w3.org/2005/Atom}title")
            or ""
        ).strip()
        link = (
            item.findtext("link")
            or ""
        ).strip()
        if not link:
            link_el = item.find("{http://www.w3.org/2005/Atom}link")
            if link_el is not None:
                link = (link_el.attrib.get("href") or "").strip()
        desc = (
            item.findtext("description")
            or item.findtext("{http://www.w3.org/2005/Atom}summary")
            or ""
        ).strip()
        desc = re.sub(r"<[^>]+>", " ", desc)
        desc = " ".join(desc.split())[:400]

        if not title and not link:
            continue
        ext_key = f"rss:{hashlib.sha256((link or title).encode('utf-8')).hexdigest()[:20]}"
        if is_external_lead_seen(ext_key):
            continue

        company, pitch = _clean_show_hn_title(title)
        mark_external_lead_seen(ext_key, "live_web_feed")
        lead = LeadInput(
            contact_name="Founder / Product Team",
            contact_role="Founder",
            company_name=company,
            company_url=link,
            inbound_source="Live RSS Feed",
            inbound_message=f"Live RSS launch signal: {title}. {pitch} {desc}".strip()[:1000],
        )
        return lead, f"Fetched live RSS item: {company}"

    return None, "No unseen items remaining in RSS feed."


async def fetch_next_from_live_web_feed(custom_feed_url: str = "") -> tuple[LeadInput | None, str]:
    """Pull real, live startup launches from Hacker News Show HN API (or custom RSS feed)."""
    if custom_feed_url.strip():
        return await _fetch_from_rss(custom_feed_url.strip())

    async with httpx.AsyncClient(timeout=12.0) as client:
        resp = await client.get(HN_SHOW_API)
        resp.raise_for_status()
        data = resp.json()

    hits = data.get("hits", [])
    for hit in hits:
        obj_id = str(hit.get("objectID") or "")
        url = (hit.get("url") or "").strip()
        title = (hit.get("title") or "").strip()
        author = (hit.get("author") or "Founder").strip()

        # Prefer real external product/company URLs (skip GitHub-only or empty URLs when possible)
        if not obj_id or not url:
            continue
        parsed = urlparse(url)
        if not parsed.netloc:
            continue

        ext_key = f"showhn:{obj_id}"
        if is_external_lead_seen(ext_key):
            continue

        company, pitch = _clean_show_hn_title(title)
        mark_external_lead_seen(ext_key, "live_web_feed")
        lead = LeadInput(
            contact_name=author,
            contact_role="Founder / Builder",
            company_name=company,
            company_url=url,
            inbound_source="Live Startup Feed (Show HN)",
            inbound_message=(
                f"Live product launch discovered on Show HN: '{title}'. "
                f"Value prop: {pitch}. Potential fit for automated B2B lead research, "
                f"CRM enrichment, and personalized outreach workflows."
            ),
        )
        return lead, f"Fetched real live startup '{company}' ({parsed.netloc}) from Show HN."

    return None, "All recent Show HN launches have already been processed."

