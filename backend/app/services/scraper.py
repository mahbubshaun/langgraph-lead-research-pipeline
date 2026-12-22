import logging
import re
from html.parser import HTMLParser
from urllib.parse import urlparse

import httpx

from app.schemas import LeadInput, LeadProfile

logger = logging.getLogger("leadgen.scraper")

FREE_EMAIL_DOMAINS = {
    "gmail.com",
    "yahoo.com",
    "outlook.com",
    "hotmail.com",
    "icloud.com",
    "proton.me",
    "protonmail.com",
}

SIGNAL_KEYWORDS = {
    "b2b": "B2B Business Model",
    "saas": "SaaS Platform",
    "enterprise": "Enterprise Focus",
    "api": "API-First / Developer Product",
    "automation": "Workflow Automation Interest",
    "ai": "AI / ML Adoption",
    "hubspot": "Uses HubSpot CRM",
    "salesforce": "Uses Salesforce CRM",
    "slack": "Uses Slack Workspace",
    "stripe": "Stripe Billing Stack",
    "soc 2": "SOC 2 Compliance",
    "series a": "Series A Growth Stage",
    "series b": "Series B Scaling Stage",
    "hiring": "Active Hiring Signal",
    "careers": "Active Hiring Signal",
    "demo": "Sales-Led Motion",
    "pricing": "Self-Serve / PLG Pricing",
}

PAIN_POINT_PATTERNS = [
    (r"manual|spreadsheet|copy[- ]?past|hours every week", "High manual operational overhead"),
    (r"slow|response time|follow[- ]?up|speed to lead", "Slow inbound lead response time"),
    (r"research|enrich|qualif|score|icp", "Unqualified leads & manual account research"),
    (r"generic|personaliz|reply rate|cold email|outreach", "Low outreach personalization & reply rates"),
    (r"hubspot|crm|slack|sync|integrat|webhook", "Disconnected CRM / Slack tooling"),
    (r"scale|sdr|headcount|cost|budget", "Scaling pipeline without adding SDR headcount"),
]


class _MetadataHTMLParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.in_title = False
        self.in_heading = False
        self.title_parts: list[str] = []
        self.meta_description = ""
        self.headings: list[str] = []
        self.text_chunks: list[str] = []
        self._skip_tags = {"script", "style", "noscript", "svg"}
        self._skip_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        tag = tag.lower()
        if tag in self._skip_tags:
            self._skip_depth += 1
            return
        if tag == "title":
            self.in_title = True
        elif tag in ("h1", "h2"):
            self.in_heading = True
        elif tag == "meta":
            attr_map = {k.lower(): (v or "") for k, v in attrs}
            if attr_map.get("name", "").lower() in ("description", "og:description") or attr_map.get(
                "property", ""
            ).lower() == "og:description":
                if not self.meta_description and attr_map.get("content"):
                    self.meta_description = attr_map["content"].strip()

    def handle_endtag(self, tag: str) -> None:
        tag = tag.lower()
        if tag in self._skip_tags and self._skip_depth > 0:
            self._skip_depth -= 1
            return
        if tag == "title":
            self.in_title = False
        elif tag in ("h1", "h2"):
            self.in_heading = False

    def handle_data(self, data: str) -> None:
        if self._skip_depth > 0:
            return
        cleaned = " ".join(data.split())
        if not cleaned:
            return
        if self.in_title:
            self.title_parts.append(cleaned)
        elif self.in_heading and len(self.headings) < 6:
            self.headings.append(cleaned[:140])
        elif len(self.text_chunks) < 60:
            self.text_chunks.append(cleaned[:200])


def _extract_domain(company_url: str, contact_email: str) -> tuple[str, str]:
    url = company_url.strip()
    if url:
        if not url.startswith(("http://", "https://")):
            url = f"https://{url}"
        parsed = urlparse(url)
        domain = (parsed.netloc or "").lower().removeprefix("www.")
        if domain:
            return domain, url

    if "@" in contact_email:
        email_domain = contact_email.split("@", 1)[1].strip().lower()
        if email_domain and email_domain not in FREE_EMAIL_DOMAINS:
            return email_domain, f"https://{email_domain}"

    return "", url


def _infer_company_name(lead_input: LeadInput, domain: str, page_title: str) -> str:
    if lead_input.company_name:
        return lead_input.company_name
    if page_title:
        primary = re.split(r"\s*[\|\-–—:]\s*", page_title)[0].strip()
        if primary and len(primary) <= 60:
            return primary
    if domain:
        root = domain.split(".")[0]
        return root.replace("-", " ").title()
    return "Inbound Prospect"


def _extract_signals(corpus: str) -> list[str]:
    lowered = corpus.lower()
    found: list[str] = []
    for kw, label in SIGNAL_KEYWORDS.items():
        if kw in lowered and label not in found:
            found.append(label)
    return found[:8]


def _extract_pain_points(message: str) -> list[str]:
    if not message:
        return ["Exploring workflow automation & outbound efficiency"]
    lowered = message.lower()
    pains: list[str] = []
    for pattern, label in PAIN_POINT_PATTERNS:
        if re.search(pattern, lowered) and label not in pains:
            pains.append(label)
    if not pains:
        pains.append("Inbound inquiry seeking scalable lead operations")
    return pains[:5]


async def scrape_inbound_lead(
    lead_input: LeadInput,
    *,
    fallback_mode: bool = False,
) -> LeadProfile:
    """Agent 1 scraping & normalization utility.

    In normal mode, attempts a live HTTP scrape of the company website (if provided)
    and extracts title, meta description, headings, and tech/buying signals.
    In fallback_mode (triggered by the LangGraph error_handler self-correction loop),
    bypasses direct HTTP scraping and derives normalized signals from email/domain/message.
    """
    domain, normalized_url = _extract_domain(
        lead_input.company_url, lead_input.contact_email
    )

    page_title = ""
    meta_description = ""
    scraped_corpus = ""
    scrape_method = "payload_enrichment_fallback" if fallback_mode else "direct_http"

    if not fallback_mode and normalized_url:
        try:
            async with httpx.AsyncClient(
                timeout=6.0,
                follow_redirects=True,
                headers={
                    "User-Agent": (
                        "Mozilla/5.0 (compatible; LeadFlowBot/1.0; +https://leadflow.ai)"
                    )
                },
            ) as client:
                resp = await client.get(normalized_url)
                if resp.status_code < 400 and "text/html" in resp.headers.get(
                    "content-type", ""
                ):
                    parser = _MetadataHTMLParser()
                    parser.feed(resp.text[:80_000])
                    page_title = " ".join(parser.title_parts)[:140]
                    meta_description = parser.meta_description[:280]
                    scraped_corpus = " ".join(
                        [page_title, meta_description, *parser.headings, *parser.text_chunks]
                    )
                else:
                    scrape_method = f"http_{resp.status_code}_partial"
        except Exception as exc:
            logger.info("Direct scrape for %s fell back cleanly: %s", normalized_url, exc)
            scrape_method = "direct_http_soft_fallback"
    elif not normalized_url:
        scrape_method = "inbound_payload_only"

    company_name = _infer_company_name(lead_input, domain, page_title)
    combined_corpus = " ".join(
        [
            company_name,
            domain,
            page_title,
            meta_description,
            scraped_corpus,
            lead_input.inbound_message,
            lead_input.contact_role,
        ]
    )

    signals = _extract_signals(combined_corpus)
    if domain and not signals:
        signals.append(f"Active corporate web presence ({domain})")

    pain_points = _extract_pain_points(lead_input.inbound_message)

    return LeadProfile(
        contact_name=lead_input.contact_name or "Operations Leader",
        contact_email=lead_input.contact_email,
        contact_role=lead_input.contact_role or "Founder / Operations Manager",
        company_name=company_name,
        company_domain=domain,
        company_url=normalized_url,
        inbound_source=lead_input.inbound_source or "Website Inbound Form",
        page_title=page_title,
        meta_description=meta_description,
        extracted_signals=signals,
        pain_points=pain_points,
        scrape_method=scrape_method,
    )

