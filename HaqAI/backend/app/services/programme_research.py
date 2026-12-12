from __future__ import annotations

from dataclasses import dataclass
from copy import deepcopy
from datetime import datetime, timezone
import hashlib
from html.parser import HTMLParser
import ipaddress
import logging
import re
import socket
import threading
import time
from urllib.parse import urljoin, urlsplit

import httpx

from app.config import Settings
from app.schemas import AssistantOnlineSource
from app.services.research import (
    SearchProviderError,
    SourceCandidate,
    TavilySearchProvider,
    classify_source_domain,
    identify_potential_conflicts,
    validate_https_source_url,
)

logger = logging.getLogger(__name__)
_FETCH_LIMIT = 768 * 1024
_HTML_NOISE = {"script", "style", "nav", "footer", "header", "noscript", "svg", "form"}
_APPLICATION_LINK_TERMS = re.compile(r"apply|application|portal|register|registration|admission|درخواست|آن لائن فارم|رجسٹریشن", re.I)
_TOKEN = re.compile(r"[a-z0-9]{3,}|[\u0600-\u06ff]{3,}", re.I)
_RESEARCH_CACHE_TTL = 15 * 60
_RESEARCH_CACHE_MAX = 128
_RESEARCH_CACHE_LOCK = threading.RLock()
_RESEARCH_CACHE: dict[str, tuple[float, ProgrammeResearchOutcome]] = {}
_STOP_WORDS = {
    "pakistan", "government", "department", "official", "scheme", "programme", "program",
    "application", "information", "apply", "applyon", "portal", "the", "and", "for", "with", "how",
    "ہے", "ہیں", "کے", "کی", "کا", "میں", "اور", "سے", "لیے", "پاکستان", "سرکاری",
}


@dataclass(frozen=True)
class ProgrammeResearchOutcome:
    status: str
    sources: list[AssistantOnlineSource]
    prompt_context: str | None
    official_information_url: str | None
    application_url: str | None
    official_source_ids: list[str]
    secondary_source_ids: list[str]
    last_verified_at: datetime | None


class _PageParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.text_parts: list[str] = []
        self.anchors: list[tuple[str, str]] = []
        self._skip_depth = 0
        self._anchor_href: str | None = None
        self._anchor_text: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in _HTML_NOISE:
            self._skip_depth += 1
        if tag == "a" and self._skip_depth == 0:
            self._anchor_href = dict(attrs).get("href")
            self._anchor_text = []
        if tag in {"p", "li", "br", "h1", "h2", "h3", "tr", "td", "section", "article"}:
            self.text_parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag == "a" and self._anchor_href:
            label = " ".join("".join(self._anchor_text).split())
            self.anchors.append((label[:240], self._anchor_href[:2048]))
            self._anchor_href = None
            self._anchor_text = []
        if tag in _HTML_NOISE and self._skip_depth:
            self._skip_depth -= 1
        if tag in {"p", "li", "h1", "h2", "h3", "tr", "td", "section", "article"}:
            self.text_parts.append("\n")

    def handle_data(self, data: str) -> None:
        if self._skip_depth:
            return
        value = " ".join(data.split())
        if value:
            self.text_parts.append(value)
            if self._anchor_href:
                self._anchor_text.append(value)

    @property
    def text(self) -> str:
        return re.sub(r"\n{2,}", "\n", " ".join(self.text_parts)).strip()


def _is_public_official_host(host: str) -> bool:
    classification, candidate = classify_source_domain(host)
    return candidate and classification in {"government_domain_candidate", "education_domain_candidate"}


def _reject_private_dns(host: str) -> None:
    try:
        address = ipaddress.ip_address(host)
        addresses = [address]
    except ValueError:
        try:
            addresses = [ipaddress.ip_address(item[4][0]) for item in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)]
        except OSError as exc:
            raise ValueError("Official page host could not be resolved") from exc
    if not addresses or any(not address.is_global for address in addresses):
        raise ValueError("Official page resolved to a non-public address")


def _fetch_official_page(url: str) -> tuple[str, str, list[tuple[str, str]]] | None:
    current, host = validate_https_source_url(url)
    if not _is_public_official_host(host):
        return None
    try:
        with httpx.Client(timeout=httpx.Timeout(4.5, connect=2.0), follow_redirects=False, trust_env=False) as client:
            for _ in range(3):
                _reject_private_dns(host)
                with client.stream("GET", current, headers={"User-Agent": "DastakPublicSourceCheck/1.0"}) as response:
                    if response.status_code in {301, 302, 303, 307, 308}:
                        location = response.headers.get("location")
                        if not location:
                            return None
                        current, host = validate_https_source_url(urljoin(current, location))
                        if not _is_public_official_host(host):
                            return None
                        continue
                    if response.status_code >= 400:
                        return None
                    content_type = response.headers.get("content-type", "").lower()
                    if "html" not in content_type and "text/plain" not in content_type:
                        return None
                    # Stream and cap the response instead of buffering an unbounded page.
                    raw = bytearray()
                    for chunk in response.iter_bytes(chunk_size=16384):
                        remaining = _FETCH_LIMIT - len(raw)
                        if remaining <= 0:
                            break
                        raw.extend(chunk[:remaining])
                        if len(chunk) > remaining:
                            break
                    encoding = response.encoding or "utf-8"
                body = bytes(raw).decode(encoding, errors="replace")
                if "html" not in content_type:
                    return re.sub(r"\s+", " ", body)[:16000], current, []
                parser = _PageParser()
                parser.feed(body)
                return parser.text[:16000], current, parser.anchors[:600]
    except (httpx.HTTPError, ValueError, UnicodeError) as exc:
        logger.info("Public programme page could not be inspected (%s)", type(exc).__name__)
        return None
    return None


def _query_terms(query: str) -> set[str]:
    return {term.casefold() for term in _TOKEN.findall(query) if term.casefold() not in _STOP_WORDS}


def _relevance(query: str, candidate: SourceCandidate, page_text: str) -> float:
    terms = _query_terms(query)
    if not terms:
        return 0.0
    content_terms = _query_terms(f"{candidate.title} {candidate.content} {page_text[:5000]}")
    return len(terms & content_terms) / len(terms)


def _excerpt(text: str, query: str, limit: int = 2400) -> str:
    cleaned = re.sub(r"\s+", " ", text).strip()
    terms = sorted(_query_terms(query), key=len, reverse=True)
    lowered = cleaned.casefold()
    locations = [lowered.find(term) for term in terms if len(term) > 4 and lowered.find(term) >= 0]
    if locations:
        start = max(0, min(locations) - 500)
        cleaned = cleaned[start : start + limit]
    return cleaned[:limit]


def _official_application_link(anchors: list[tuple[str, str]], base_url: str) -> str | None:
    base_host = urlsplit(base_url).hostname or ""
    for label, href in anchors:
        if not _APPLICATION_LINK_TERMS.search(f"{label} {href}"):
            continue
        try:
            normalized, host = validate_https_source_url(urljoin(base_url, href))
        except ValueError:
            continue
        if host == base_host or host.endswith("." + base_host) or _is_public_official_host(host):
            return normalized
    return None


def _research_programme_uncached(query: str, settings: Settings) -> ProgrammeResearchOutcome:
    provider = TavilySearchProvider(settings)
    candidates = provider.search(query, max_results=10)
    if not any(item.official_domain_candidate for item in candidates):
        # Broad search often ranks unofficial mirrors and news pages above the
        # department's own site. Try the same terms within Pakistan government
        # and public education domains before giving up on official evidence.
        try:
            official_candidates = provider.search(
                query,
                max_results=10,
                include_domains=["gov.pk", "edu.pk"],
            )
        except SearchProviderError as exc:
            logger.warning("Tavily official-domain search failed: %s", type(exc).__name__)
            official_candidates = []
        if official_candidates:
            combined: list[SourceCandidate] = []
            seen_urls: set[str] = set()
            for candidate in [*official_candidates, *candidates]:
                if candidate.url in seen_urls:
                    continue
                seen_urls.add(candidate.url)
                combined.append(candidate)
            candidates = identify_potential_conflicts(combined)
    if not candidates:
        return ProgrammeResearchOutcome("no_results", [], None, None, None, [], [], None)

    fetched: dict[str, tuple[str, str, list[tuple[str, str]]]] = {}
    ranked_official = [item for item in candidates if item.official_domain_candidate]
    # Inspect a small, relevant subset of public government/education pages.
    for candidate in ranked_official[:3]:
        result = _fetch_official_page(candidate.url)
        if result:
            fetched[candidate.url] = result

    rows: list[AssistantOnlineSource] = []
    context: list[str] = []
    official_source_ids: list[str] = []
    secondary_source_ids: list[str] = []
    best_official: tuple[float, str, int] | None = None
    application_url: str | None = None
    retrieved_at = datetime.now(timezone.utc)

    for index, candidate in enumerate(candidates[:10]):
        source_id = f"S{index + 1}"
        result = fetched.get(candidate.url) if candidate.official_domain_candidate else None
        page_text = result[0] if result else ""
        source_url = result[1] if result else candidate.url
        page_anchors = result[2] if result else []
        source_text = page_text or candidate.content
        inspected = bool(page_text)
        is_official = candidate.official_domain_candidate
        score = _relevance(query, candidate, page_text or candidate.content)
        programme_relevant = score >= 0.25
        if is_official and inspected and programme_relevant:
            official_source_ids.append(source_id)
            if best_official is None or score > best_official[0]:
                best_official = (score, source_url, index)
            candidate_application_url = _official_application_link(page_anchors, source_url)
            if not application_url and candidate_application_url:
                application_url = candidate_application_url
        else:
            secondary_source_ids.append(source_id)

        snippet = _excerpt(source_text, query)
        rows.append(
            AssistantOnlineSource(
                id=source_id,
                title=candidate.title[:500],
                url=source_url,
                domain=candidate.domain,
                source_classification=candidate.source_classification,
                official_domain_candidate=is_official,
                page_inspected=inspected,
                programme_relevant=programme_relevant,
                retrieved_at=candidate.retrieved_at,
                snippet=snippet,
                potential_conflicts=list(candidate.potential_conflicts),
            )
        )
        evidence_label = "official-domain page inspected (domain alone is not scheme verification)" if inspected and is_official else (
            "government/education domain candidate (search excerpt only; not verified)" if is_official else "secondary source; not official confirmation"
        )
        context.extend(
            [f"[{source_id}] {candidate.title}", f"URL: {source_url}", f"Evidence class: {evidence_label}",
             f"Potential conflicting candidate URLs: {', '.join(candidate.potential_conflicts) or 'none detected'}",
             f"Excerpt: {snippet}", ""]
        )

    info_url = best_official[1] if best_official else None
    # A search result or a failed page fetch is not an official verification.
    verified_at = retrieved_at if official_source_ids else None
    return ProgrammeResearchOutcome(
        status="results_found",
        sources=rows,
        prompt_context="\n".join(context)[:22000] if context else None,
        official_information_url=info_url,
        application_url=application_url,
        official_source_ids=official_source_ids,
        secondary_source_ids=secondary_source_ids,
        last_verified_at=verified_at,
    )


def research_programme(query: str, settings: Settings) -> ProgrammeResearchOutcome:
    """Cache bounded search results for 15 minutes; failures are retried live."""
    normalized_query = " ".join(query.casefold().split())
    key = hashlib.sha256(
        f"{settings.tavily_api_key.strip()}\0{normalized_query}".encode("utf-8")
    ).hexdigest()
    cache_allowed = bool(settings.tavily_api_key.strip())
    if cache_allowed:
        with _RESEARCH_CACHE_LOCK:
            cached = _RESEARCH_CACHE.get(key)
            if cached and time.monotonic() - cached[0] < _RESEARCH_CACHE_TTL:
                return deepcopy(cached[1])
            if cached:
                _RESEARCH_CACHE.pop(key, None)

    outcome = _research_programme_uncached(query, settings)
    if cache_allowed and outcome.status in {"results_found", "no_results"}:
        with _RESEARCH_CACHE_LOCK:
            if len(_RESEARCH_CACHE) >= _RESEARCH_CACHE_MAX:
                oldest = min(_RESEARCH_CACHE, key=lambda item: _RESEARCH_CACHE[item][0])
                _RESEARCH_CACHE.pop(oldest, None)
            _RESEARCH_CACHE[key] = (time.monotonic(), deepcopy(outcome))
    return outcome

