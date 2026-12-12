from datetime import datetime, timezone

from app.config import Settings
from app.services.programme_research import _research_programme_uncached
from app.services.research import SourceCandidate, TavilySearchProvider


def _candidate(*, title: str, url: str, domain: str, content: str, official: bool) -> SourceCandidate:
    return SourceCandidate(
        title=title,
        url=url,
        domain=domain,
        content=content,
        score=0.9,
        source_classification="government_domain_candidate" if official else "unclassified",
        official_domain_candidate=official,
        retrieved_at=datetime.now(timezone.utc),
        source_metadata={"provider": "tavily"},
    )


def test_programme_research_scopes_second_search_to_official_domains(monkeypatch) -> None:
    searched_domains = []

    def fake_search(self, query, max_results=5, include_domains=None):
        searched_domains.append(include_domains)
        if include_domains:
            return [
                _candidate(
                    title="Benazir Income Support Programme",
                    url="https://bisp.gov.pk/programmes/kafaalat",
                    domain="bisp.gov.pk",
                    content="BISP Kafalat registration and eligibility information.",
                    official=True,
                )
            ]
        return [
            _candidate(
                title="BISP registration update",
                url="https://news.example/bisp-registration",
                domain="news.example",
                content="BISP Kafalat registration information from a secondary report.",
                official=False,
            )
        ]

    monkeypatch.setattr(TavilySearchProvider, "search", fake_search)
    monkeypatch.setattr(
        "app.services.programme_research._fetch_official_page",
        lambda url: (
            "BISP Kafalat registration and eligibility. Apply at the official portal.",
            url,
            [("Apply now", "/apply")],
        ),
    )

    result = _research_programme_uncached(
        "BISP Kafalat registration Pakistan",
        Settings(tavily_api_key="test-key"),
    )

    assert searched_domains == [None, ["gov.pk", "edu.pk"]]
    assert result.official_source_ids == ["S1"]
    assert result.official_information_url == "https://bisp.gov.pk/programmes/kafaalat"
    assert result.application_url == "https://bisp.gov.pk/apply"
    assert result.sources[0].page_inspected is True
    assert result.sources[0].programme_relevant is True
    assert result.sources[1].official_domain_candidate is False
