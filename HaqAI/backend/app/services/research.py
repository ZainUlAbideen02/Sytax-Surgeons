from dataclasses import dataclass
from datetime import datetime, timezone
import ipaddress
import logging
import re
from typing import Any, Protocol
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

import httpx

from app.config import Settings, get_settings

logger = logging.getLogger(__name__)
TAVILY_SEARCH_URL = "https://api.tavily.com/search"
MAX_QUERY_LENGTH = 300
MAX_RESULTS = 10


class SearchProviderError(RuntimeError):
    """Base error for live research provider failures."""


class SearchProviderNotConfigured(SearchProviderError):
    """Raised when Tavily credentials are not configured."""


class SearchProviderUnavailable(SearchProviderError):
    """Raised for a timeout, provider failure, or invalid response."""


@dataclass(frozen=True)
class SourceCandidate:
    title: str
    url: str
    domain: str
    content: str
    score: float
    source_classification: str
    official_domain_candidate: bool
    retrieved_at: datetime
    source_metadata: dict[str, Any]
    potential_conflicts: tuple[str, ...] = ()


class SearchProvider(Protocol):
    def search(
        self,
        query: str,
        max_results: int = 5,
        include_domains: list[str] | None = None,
    ) -> list[SourceCandidate]:
        """Search the public web and return source-attributed candidates."""


def validate_https_source_url(value: str) -> tuple[str, str]:
    """Return a normalized HTTPS URL and public hostname, rejecting unsafe URLs."""
    try:
        raw_value = value.strip()
        if len(raw_value) > 2048:
            raise ValueError("Source URLs cannot exceed 2048 characters")
        parsed = urlsplit(raw_value)
        host = (parsed.hostname or "").encode("idna").decode("ascii").lower().rstrip(".")
        port = parsed.port
    except (ValueError, UnicodeError, AttributeError) as exc:
        raise ValueError("Source URL is invalid") from exc
    if parsed.scheme.lower() != "https" or not host or parsed.username or parsed.password:
        raise ValueError("Source URLs must be valid HTTPS URLs")
    if len(host) > 253:
        raise ValueError("Source URL hostname is too long")
    if port not in (None, 443):
        raise ValueError("Source URLs must use the standard HTTPS port")
    if host == "localhost" or host.endswith((".localhost", ".local", ".internal")):
        raise ValueError("Local and internal source URLs are not allowed")
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        ip = None
    if ip is not None and not ip.is_global:
        raise ValueError("Private and non-public source addresses are not allowed")
    normalized = urlunsplit(
        ("https", host, parsed.path or "/", parsed.query, "")
    )
    return normalized, host


def classify_source_domain(domain: str) -> tuple[str, bool]:
    host = domain.lower().rstrip(".")
    if host == "gov.pk" or host.endswith((".gov.pk", ".gop.pk")):
        return "government_domain_candidate", True
    if host == "edu.pk" or host.endswith(".edu.pk"):
        return "education_domain_candidate", True
    return "unclassified", False


def normalize_query_key(value: str) -> str:
    return " ".join(value.casefold().split())[:MAX_QUERY_LENGTH]


def normalize_search_domain(value: str) -> str:
    host = value.strip().lower().rstrip(".")
    if host.startswith("www."):
        host = host[4:]
    _url, parsed_host = validate_https_source_url(f"https://{host}/")
    return parsed_host


def canonicalize_candidate_url(value: str) -> tuple[str, str]:
    """Normalize URL identity for global candidate de-duplication."""
    normalized, domain = validate_https_source_url(value)
    parsed = urlsplit(normalized)
    canonical_domain = domain.removeprefix("www.")
    retained_query = [
        (key, item)
        for key, item in parse_qsl(parsed.query, keep_blank_values=True)
        if not key.casefold().startswith("utm_")
        and key.casefold() not in {"fbclid", "gclid", "mc_cid", "mc_eid"}
    ]
    retained_query.sort()
    path = parsed.path.rstrip("/") or "/"
    canonical = urlunsplit(("https", canonical_domain, path, urlencode(retained_query), ""))
    return canonical, canonical_domain


def _bounded_score(value: Any) -> float:
    try:
        score = float(value)
    except (TypeError, ValueError):
        score = 0.0
    return min(max(score, 0.0), 1.0)


def _rank_score(provider_score: Any, is_official_candidate: bool) -> float:
    # Tavily relevance is the base score; likely official government domains get
    # a modest discovery boost, while still remaining explicitly unverified.
    return min(_bounded_score(provider_score) + (0.12 if is_official_candidate else 0.0), 1.0)


def _fact_markers(text: str) -> set[str]:
    date_markers = re.findall(
        r"\b(?:19|20)\d{2}\b|\b\d{1,2}[/-]\d{1,2}[/-](?:\d{2}|\d{4})\b",
        text,
        flags=re.IGNORECASE,
    )
    amount_markers = re.findall(
        r"\b(?:PKR|Rs\.?|rupees?)\s*[\d,]+(?:\.\d+)?\s*(?:thousand|million|lakh|crore)?\b",
        text,
        flags=re.IGNORECASE,
    )
    return {re.sub(r"\s+", " ", marker.casefold()).strip() for marker in date_markers + amount_markers}


def _title_similarity(left: str, right: str) -> float:
    token_pattern = re.compile(r"[a-z0-9]{2,}", re.IGNORECASE)
    left_tokens = {token.casefold() for token in token_pattern.findall(left)}
    right_tokens = {token.casefold() for token in token_pattern.findall(right)}
    if not left_tokens or not right_tokens:
        return 0.0
    return len(left_tokens & right_tokens) / len(left_tokens | right_tokens)


def identify_potential_conflicts(results: list[SourceCandidate]) -> list[SourceCandidate]:
    """Flag same-subject results whose visible dates or amounts disagree."""
    conflict_urls: dict[int, set[str]] = {i: set() for i in range(len(results))}
    for i, left in enumerate(results):
        left_facts = _fact_markers(f"{left.title} {left.content}")
        if not left_facts:
            continue
        for j in range(i + 1, len(results)):
            right = results[j]
            if left.domain == right.domain or _title_similarity(left.title, right.title) < 0.5:
                continue
            right_facts = _fact_markers(f"{right.title} {right.content}")
            if right_facts and left_facts != right_facts:
                conflict_urls[i].add(right.url)
                conflict_urls[j].add(left.url)
    return [
        SourceCandidate(
            title=result.title,
            url=result.url,
            domain=result.domain,
            content=result.content,
            score=result.score,
            source_classification=result.source_classification,
            official_domain_candidate=result.official_domain_candidate,
            retrieved_at=result.retrieved_at,
            source_metadata=result.source_metadata,
            potential_conflicts=tuple(sorted(conflict_urls[index])),
        )
        for index, result in enumerate(results)
    ]


class TavilySearchProvider:
    """HTTPX implementation of the shared SearchProvider contract."""

    def __init__(self, settings: Settings | None = None) -> None:
        self.settings = settings or get_settings()

    def search(
        self,
        query: str,
        max_results: int = 5,
        include_domains: list[str] | None = None,
    ) -> list[SourceCandidate]:
        normalized_query = " ".join(query.split())
        if not normalized_query or len(normalized_query) > MAX_QUERY_LENGTH:
            raise ValueError("Search query must be between 1 and 300 characters")
        if not self.settings.tavily_api_key.strip():
            raise SearchProviderNotConfigured(
                "Web research is not configured. Set TAVILY_API_KEY on the backend."
            )
        result_count = min(max(int(max_results), 1), MAX_RESULTS)
        payload = {
            "api_key": self.settings.tavily_api_key.strip(),
            "query": normalized_query,
            "topic": "general",
            "search_depth": "advanced",
            "max_results": result_count,
            "include_answer": False,
            "include_raw_content": False,
        }
        if include_domains:
            try:
                payload["include_domains"] = sorted(
                    {normalize_search_domain(domain) for domain in include_domains}
                )
            except ValueError as exc:
                raise ValueError("Search scope contains an invalid domain") from exc
        try:
            with httpx.Client(timeout=httpx.Timeout(15.0), follow_redirects=False) as client:
                response = client.post(TAVILY_SEARCH_URL, json=payload)
        except httpx.HTTPError as exc:
            logger.warning("Tavily request failed: %s", type(exc).__name__)
            raise SearchProviderUnavailable("Web research service could not be reached") from exc

        if response.status_code in (401, 403):
            raise SearchProviderNotConfigured("Web research credentials were rejected")
        if response.status_code == 429 or response.status_code >= 500:
            raise SearchProviderUnavailable("Web research service is temporarily unavailable")
        if response.status_code >= 400:
            logger.warning("Tavily returned HTTP %s", response.status_code)
            raise SearchProviderUnavailable("Web research service rejected the request")
        try:
            body = response.json()
        except ValueError as exc:
            raise SearchProviderUnavailable("Web research service returned invalid data") from exc
        raw_results = body.get("results") if isinstance(body, dict) else None
        if not isinstance(raw_results, list):
            raise SearchProviderUnavailable("Web research service returned invalid results")

        retrieved_at = datetime.now(timezone.utc)
        candidates: list[SourceCandidate] = []
        for item in raw_results[:result_count]:
            if not isinstance(item, dict):
                continue
            raw_url = item.get("url")
            if not isinstance(raw_url, str):
                continue
            try:
                url, domain = validate_https_source_url(raw_url)
            except ValueError:
                # Do not return insecure, local, or malformed result URLs.
                continue
            title = item.get("title")
            if not isinstance(title, str) or not title.strip():
                title = domain
            content = item.get("content")
            if not isinstance(content, str):
                content = ""
            content = content[:12000]
            classification, official_candidate = classify_source_domain(domain)
            base_score = _bounded_score(item.get("score"))
            rank_score = _rank_score(base_score, official_candidate)
            candidates.append(
                SourceCandidate(
                    title=title.strip()[:500],
                    url=url,
                    domain=domain,
                    content=content,
                    score=rank_score,
                    source_classification=classification,
                    official_domain_candidate=official_candidate,
                    retrieved_at=retrieved_at,
                    source_metadata={
                        "provider": "tavily",
                        "provider_score": base_score,
                        "ranking_score": rank_score,
                        "domain": domain,
                        "source_classification": classification,
                    },
                )
            )
        candidates.sort(key=lambda candidate: candidate.score, reverse=True)
        return identify_potential_conflicts(candidates)
