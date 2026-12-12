"""Fetch known official programme pages and queue source changes for review."""

from datetime import datetime, timedelta, timezone
from hashlib import sha256
from html import unescape
import re

import httpx
from sqlalchemy import or_, select
from sqlalchemy.orm import Session, joinedload

from app.opportunity_models import Opportunity, OpportunitySource, OpportunityVerification


SUCCESS_INTERVAL = timedelta(days=14)
FAILURE_RETRY_INTERVAL = timedelta(hours=24)
MAX_PAGE_BYTES = 5 * 1024 * 1024


def _page_hash(content: bytes, content_type: str) -> str:
    if "html" in content_type.lower() or "text/" in content_type.lower():
        text = content.decode("utf-8", errors="replace")
        text = re.sub(r"(?is)<(script|style|noscript)\b[^>]*>.*?</\1\s*>", " ", text)
        text = re.sub(r"(?s)<!--.*?-->", " ", text)
        text = unescape(re.sub(r"(?s)<[^>]+>", " ", text))
        text = " ".join(text.split())
        content = text.encode("utf-8")
    return sha256(content).hexdigest()


def _fetch_source(url: str, registered_domain: str) -> tuple[str, str]:
    original_domain = registered_domain.casefold().removeprefix("www.")
    if not original_domain.endswith((".gov.pk", ".edu.pk", ".org.pk", ".edu.cn", ".campuschina.org")):
        raise ValueError("source domain is outside the automatic government-source allowlist")
    with httpx.Client(timeout=15.0, follow_redirects=True, headers={"User-Agent": "DastakOfficialSourceMonitor/1.0"}) as client:
        with client.stream("GET", url) as response:
            response.raise_for_status()
            final_host = (response.url.host or "").casefold().removeprefix("www.")
            if final_host != original_domain and not final_host.endswith(f".{original_domain}"):
                raise ValueError("official source redirected to a different domain")
            chunks: list[bytes] = []
            byte_count = 0
            for chunk in response.iter_bytes(64 * 1024):
                byte_count += len(chunk)
                if byte_count > MAX_PAGE_BYTES:
                    raise ValueError("official source page exceeded the size limit")
                chunks.append(chunk)
            content_type = response.headers.get("content-type", "")
    return _page_hash(b"".join(chunks), content_type), final_host


def check_due_opportunity_sources(db: Session, *, limit: int = 25) -> dict[str, int]:
    now = datetime.now(timezone.utc)
    success_cutoff = now - SUCCESS_INTERVAL
    failure_cutoff = now - FAILURE_RETRY_INTERVAL
    statement = (
        select(OpportunitySource)
        .options(joinedload(OpportunitySource.opportunity))
        .where(
            OpportunitySource.is_official.is_(True),
            OpportunitySource.change_pending.is_(False),
            or_(
                OpportunitySource.last_checked_at.is_(None),
                OpportunitySource.last_checked_at < success_cutoff,
                (OpportunitySource.last_check_error.is_not(None))
                & (OpportunitySource.last_checked_at < failure_cutoff),
            ),
        )
        .order_by(OpportunitySource.last_checked_at.asc().nullsfirst())
        .limit(limit)
    )
    rows = list(db.scalars(statement).unique())
    checked = changed = failed = 0
    for source in rows:
        opportunity = source.opportunity
        source.last_checked_at = now
        try:
            content_hash, _host = _fetch_source(source.url, source.domain)
            old_hash = source.content_hash
            source.content_hash = content_hash
            source.last_successful_check_at = now
            source.last_check_error = None
            if old_hash is not None and old_hash != content_hash:
                source.change_pending = True
                source.change_detected_at = now
                opportunity.source_review_pending = True
                opportunity.verification_status = "needs_review"
                opportunity.verified_at = None
                opportunity.verified_by = None
                db.add(OpportunityVerification(
                    opportunity_id=opportunity.id,
                    verified_by=None,
                    verification_status="needs_review",
                    notes="The official source page changed since the last successful check. Review its current facts before republishing.",
                    verified_at=now,
                    source_snapshot=[{"url": source.url, "domain": source.domain, "content_hash": content_hash}],
                ))
                changed += 1
        except Exception as exc:  # noqa: BLE001 - a source outage must not stop the scheduled batch
            source.last_check_error = type(exc).__name__[:300]
            failed += 1
        checked += 1
    db.commit()
    return {"checked": checked, "changed": changed, "failed": failed}
