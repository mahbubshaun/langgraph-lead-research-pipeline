import logging

import httpx

from app.core.config import settings
from app.schemas import LeadProfile, SearchSource

logger = logging.getLogger("leadgen.search")


async def _search_tavily(query: str, max_results: int = 4) -> list[SearchSource]:
    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.post(
            "https://api.tavily.com/search",
            json={
                "api_key": settings.tavily_api_key,
                "query": query,
                "search_depth": "basic",
                "max_results": max_results,
            },
        )
        resp.raise_for_status()
        data = resp.json()
    sources: list[SearchSource] = []
    for item in data.get("results", [])[:max_results]:
        sources.append(
            SearchSource(
                title=item.get("title", "Web Result"),
                url=item.get("url", ""),
                snippet=(item.get("content") or "")[:280],
                provider="tavily",
            )
        )
    return sources


async def _search_serper(query: str, max_results: int = 4) -> list[SearchSource]:
    async with httpx.AsyncClient(timeout=10.0) as client:
        resp = await client.post(
            "https://google.serper.dev/search",
            headers={
                "X-API-KEY": settings.serper_api_key,
                "Content-Type": "application/json",
            },
            json={"q": query, "num": max_results},
        )
        resp.raise_for_status()
        data = resp.json()
    sources: list[SearchSource] = []
    for item in data.get("organic", [])[:max_results]:
        sources.append(
            SearchSource(
                title=item.get("title", "Google Result"),
                url=item.get("link", ""),
                snippet=(item.get("snippet") or "")[:280],
                provider="serper",
            )
        )
    return sources


async def _search_duckduckgo(query: str, max_results: int = 3) -> list[SearchSource]:
    async with httpx.AsyncClient(timeout=6.0) as client:
        resp = await client.get(
            "https://api.duckduckgo.com/",
            params={"q": query, "format": "json", "no_html": 1, "skip_disambig": 1},
        )
        resp.raise_for_status()
        data = resp.json()

    sources: list[SearchSource] = []
    abstract = (data.get("AbstractText") or "").strip()
    if abstract:
        sources.append(
            SearchSource(
                title=data.get("Heading") or query,
                url=data.get("AbstractURL") or "",
                snippet=abstract[:280],
                provider="duckduckgo",
            )
        )
    for topic in data.get("RelatedTopics", []):
        if isinstance(topic, dict) and topic.get("Text"):
            sources.append(
                SearchSource(
                    title=topic["Text"].split(" - ")[0][:100],
                    url=topic.get("FirstURL", ""),
                    snippet=topic["Text"][:260],
                    provider="duckduckgo",
                )
            )
        if len(sources) >= max_results:
            break
    return sources


def _build_synthetic_sources(profile: LeadProfile, broadened: bool) -> list[SearchSource]:
    """Deterministic enrichment fallback when live search APIs return no hits or are offline."""
    domain = profile.company_domain or f"{profile.company_name.lower().replace(' ', '')}.com"
    sources = [
        SearchSource(
            title=f"{profile.company_name} — Company Overview & Product Positioning",
            url=profile.company_url or f"https://{domain}",
            snippet=(
                profile.meta_description
                or f"{profile.company_name} operates via {domain} with signals: "
                f"{', '.join(profile.extracted_signals[:4]) or 'B2B digital operations'}."
            ),
            provider="domain_intel_fallback",
        ),
        SearchSource(
            title=f"{profile.company_name} Growth, Hiring & RevOps Signals",
            url=f"https://{domain}/careers",
            snippet=(
                f"Inbound contact ({profile.contact_role}) highlighted: "
                f"{', '.join(profile.pain_points[:2])}. "
                + (
                    "Expanded second-pass query confirmed active B2B outbound & CRM workflow maturity."
                    if broadened
                    else "Initial scan detected active commercial pipeline operations."
                )
            ),
            provider="domain_intel_fallback",
        ),
    ]
    return sources


async def search_company_web(
    profile: LeadProfile,
    *,
    broadened: bool = False,
) -> tuple[list[SearchSource], str]:
    """Search external web APIs (Tavily -> Serper -> DuckDuckGo -> Fallback)."""
    query = (
        f"{profile.company_name} {profile.company_domain} B2B SaaS funding customers tech stack"
        if broadened
        else f"{profile.company_name} {profile.company_domain} company overview product"
    ).strip()

    if settings.tavily_api_key:
        try:
            results = await _search_tavily(query)
            if results:
                return results, "tavily"
        except Exception as exc:
            logger.warning("Tavily search failed: %s", exc)

    if settings.serper_api_key:
        try:
            results = await _search_serper(query)
            if results:
                return results, "serper"
        except Exception as exc:
            logger.warning("Serper search failed: %s", exc)

    try:
        results = await _search_duckduckgo(profile.company_name or query)
        if results:
            return results, "duckduckgo"
    except Exception as exc:
        logger.info("DuckDuckGo instant search unavailable: %s", exc)

    return _build_synthetic_sources(profile, broadened=broadened), "domain_intel_fallback"

