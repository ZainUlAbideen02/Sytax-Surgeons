import json
from datetime import datetime, timezone

import httpx
import pytest

from app.models import AIUsageLog, DocumentAnalysis
from app.services.openrouter import (
    OpenRouterConfigError,
    OpenRouterResponseError,
    analyze_with_openrouter,
)
from app.services.privacy import mask_sensitive_pii
from app.services.research import SourceCandidate, TavilySearchProvider
from tests.conftest import mint_supabase_jwt


def test_pii_masking_before_ai() -> None:
    raw = (
        "Applicant CNIC 35202-1234567-1, phone +92 300 1234567 or 0321-7654321, "
        "IBAN PK36SCBL0000001123456702, email citizen@example.pk. Scheme: BISP Kafalat."
    )
    masked, categories = mask_sensitive_pii(raw)
    assert "35202-1234567-1" not in masked
    assert "0321-7654321" not in masked
    assert "1234567" not in masked
    assert "PK36SCBL0000001123456702" not in masked
    assert "citizen@example.pk" not in masked
    assert "BISP Kafalat" in masked
    assert set(categories) == {"cnic", "iban", "phone", "email"}


def test_openrouter_rejects_missing_key_and_invalid_schema(test_settings, monkeypatch) -> None:
    test_settings.openrouter_api_key = ""
    with pytest.raises(OpenRouterConfigError):
        analyze_with_openrouter(
            question="Explain BISP",
            document_text=None,
            preferred_language="en",
            settings=test_settings,
        )

    test_settings.openrouter_api_key = "sk-or-test"

    class BadResp:
        status_code = 200
        text = "{}"

        def json(self):
            return {"choices": [{"message": {"content": "Not valid json at all"}}]}

    monkeypatch.setattr(httpx.Client, "post", lambda *args, **kwargs: BadResp())
    with pytest.raises(OpenRouterResponseError):
        analyze_with_openrouter(
            question="Explain BISP",
            document_text=None,
            preferred_language="en",
            settings=test_settings,
        )


def test_assistant_chat_persistence_isolation_and_error_handling(client, monkeypatch) -> None:
    test_client, session, rsa_keys, _ = client
    captured_payloads: list[dict] = []

    valid_structured = {
        "document_type": "SMS Notice",
        "detected_language": "en",
        "summary": "This message claims you can check BISP eligibility.",
        "what_it_means": "Verify through official 8171 channels before sharing details.",
        "department": "Benazir Income Support Programme (BISP)",
        "benefits": ["Quarterly cash assistance if eligible"],
        "eligibility": ["Low-income households meeting PMT criteria"],
        "geographic_scope": "Nationwide (Pakistan)",
        "required_documents": ["Valid CNIC"],
        "application_method": "Visit nearest BISP Tehsil office",
        "application_steps": ["Visit BISP office with original CNIC"],
        "deadline": None,
        "official_links": [],
        "important_warnings": ["Never pay a fee or share OTPs with unknown numbers."],
        "uncertainties": ["Exact eligibility cannot be verified without checking 8171 portal."],
        "next_steps": ["Send CNIC to official 8171 SMS or visit Tehsil office."],
        "extracted_facts": ["Mentions BISP eligibility notice."],
        "ai_inferred_notes": ["Standard BISP verification uses 8171."],
    }

    class FakeOpenRouterResp:
        status_code = 200
        text = "ok"

        def json(self):
            return {
                "model": "openai/gpt-4o-mini",
                "provider": "OpenAI",
                "choices": [{"message": {"content": json.dumps(valid_structured)}}],
                "usage": {"prompt_tokens": 120, "completion_tokens": 90, "total_tokens": 210, "cost": 0.0002},
            }

    orig_post = httpx.Client.post

    def fake_post(self, url, *args, **kwargs):
        if str(url).startswith("https://openrouter.ai"):
            captured_payloads.append(kwargs.get("json"))
            return FakeOpenRouterResp()
        return orig_post(self, url, *args, **kwargs)

    monkeypatch.setattr(httpx.Client, "post", fake_post)

    alice_token = mint_supabase_jwt(rsa_keys["priv1"], sub="00000000-0000-4000-8000-000000000002", email="alice@example.com")
    bob_token = mint_supabase_jwt(rsa_keys["priv1"], sub="00000000-0000-4000-8000-000000000003", email="bob@example.com")

    chat_res = test_client.post(
        "/api/v1/assistant/chat",
        headers={"Authorization": f"Bearer {alice_token}"},
        json={
            "pasted_text": "CNIC 35202-1234567-1 ko BISP 8171 se message mila hai. Call 03001234567.",
            "input_source": "sms",
            "preferred_language": "en",
        },
    )
    assert chat_res.status_code == 200
    data = chat_res.json()
    conv_id = data["conversation_id"]
    assert "cnic" in data["pii_redacted_categories"]
    assert "phone" in data["pii_redacted_categories"]
    assert data["analysis"]["structured_response"]["department"] == "Benazir Income Support Programme (BISP)"
    assert data["analysis"]["structured_response"]["online_research_status"] == "unavailable"
    assert data["analysis"]["total_tokens"] == 210

    # Ensure raw CNIC was NOT sent to OpenRouter
    sent_text = json.dumps(captured_payloads[0])
    assert "35202-1234567-1" not in sent_text
    assert "03001234567" not in sent_text
    assert "[REDACTED_CNIC]" in sent_text

    # AI usage log persisted
    assert session.query(AIUsageLog).filter(AIUsageLog.status == "success").count() == 1

    # Bob cannot read or delete Alice's conversation
    assert (
        test_client.get(
            f"/api/v1/assistant/conversations/{conv_id}",
            headers={"Authorization": f"Bearer {bob_token}"},
        ).status_code
        == 404
    )
    assert (
        test_client.delete(
            f"/api/v1/assistant/conversations/{conv_id}",
            headers={"Authorization": f"Bearer {bob_token}"},
        ).status_code
        == 404
    )

    # Alice can retrieve conversation detail
    detail_res = test_client.get(
        f"/api/v1/assistant/conversations/{conv_id}",
        headers={"Authorization": f"Bearer {alice_token}"},
    )
    assert detail_res.status_code == 200
    assert len(detail_res.json()["messages"]) == 2

    # Simulate invalid OpenRouter response -> returns 502 and logs failure cleanly
    class BadOpenRouterResp:
        status_code = 200
        text = "bad"

        def json(self):
            return {"choices": [{"message": {"content": "{bad json"}}]}

    def fake_bad_post(self, url, *args, **kwargs):
        if str(url).startswith("https://openrouter.ai"):
            return BadOpenRouterResp()
        return orig_post(self, url, *args, **kwargs)

    monkeypatch.setattr(httpx.Client, "post", fake_bad_post)
    fail_res = test_client.post(
        "/api/v1/assistant/chat",
        headers={"Authorization": f"Bearer {alice_token}"},
        json={"question": "Explain the BISP eligibility notice again", "input_source": "text", "preferred_language": "en"},
    )
    assert fail_res.status_code == 502
    assert session.query(DocumentAnalysis).filter(DocumentAnalysis.processing_status == "failed").count() == 1

    # Alice deletes conversation
    assert (
        test_client.delete(
            f"/api/v1/assistant/conversations/{conv_id}",
            headers={"Authorization": f"Bearer {alice_token}"},
        ).status_code
        == 204
    )


def test_automatic_online_research_sends_only_masked_programme_query_and_keeps_citations(client, monkeypatch) -> None:
    test_client, _session, rsa_keys, _settings = client
    searched_queries: list[tuple[str, list[str] | None]] = []
    openrouter_payloads: list[dict] = []

    def fake_search(self, query, max_results=5, include_domains=None):
        searched_queries.append((query, include_domains))
        return [
            SourceCandidate(
                title="BISP public notice",
                url="https://www.bisp.gov.pk/notices/example",
                domain="www.bisp.gov.pk",
                content="The notice asks applicants to check their eligibility using official BISP channels.",
                score=0.95,
                source_classification="government_domain_candidate",
                official_domain_candidate=True,
                retrieved_at=datetime.now(timezone.utc),
                source_metadata={"provider": "tavily"},
            )
        ]

    monkeypatch.setattr(TavilySearchProvider, "search", fake_search)
    from app.services import programme_research

    monkeypatch.setattr(
        programme_research,
        "_fetch_official_page",
        lambda url: (
            "BISP Kafalat. Registration is open. Applicants can apply at the nearest BISP Tehsil office.",
            url,
            [("Apply now", "/apply")],
        ),
    )

    class FakeOpenRouterResp:
        status_code = 200
        text = "ok"

        def json(self):
            return {
                "model": "openai/gpt-4o-mini",
                "provider": "OpenAI",
                "choices": [{
                    "message": {
                        "content": json.dumps({
                            "summary": "Check the notice with BISP.",
                            "what_it_means": "The page describes an eligibility check.",
                            "online_facts": [{
                                "fact": "The retrieved page says applicants should check eligibility through BISP.",
                                "source_ids": ["S1"],
                            }],
                            "programme_name": "BISP Kafalat",
                            "application_status": "open",
                            "application_status_source_ids": ["S1"],
                            "application_steps": ["Visit the BISP Tehsil office."],
                            "application_step_source_ids": ["S1"],
                        })
                    }
                }],
                "usage": {"prompt_tokens": 40, "completion_tokens": 30, "total_tokens": 70},
            }

    original_post = httpx.Client.post

    def fake_post(self, url, *args, **kwargs):
        if str(url).startswith("https://openrouter.ai"):
            openrouter_payloads.append(kwargs.get("json"))
            return FakeOpenRouterResp()
        return original_post(self, url, *args, **kwargs)

    monkeypatch.setattr(httpx.Client, "post", fake_post)

    token = mint_supabase_jwt(
        rsa_keys["priv1"],
        sub="00000000-0000-4000-8000-000000000011",
        email="research@example.com",
    )
    response = test_client.post(
        "/api/v1/assistant/chat",
        headers={"Authorization": f"Bearer {token}"},
        json={
            "question": "Can I check BISP with CNIC 35202-1234567-1?",
            "pasted_text": "PRIVATE SMS TEXT MUST NOT BE USED AS THE SEARCH QUERY",
            "input_source": "document_plus_question",
            "preferred_language": "en",
            "include_online_research": True,
        },
    )

    assert response.status_code == 200
    data = response.json()["analysis"]["structured_response"]
    assert data["online_research_status"] == "results_found"
    assert data["online_facts"][0]["source_ids"] == ["S1"]
    assert data["online_sources"][0]["url"] == "https://www.bisp.gov.pk/notices/example"
    assert data["online_sources"][0]["page_inspected"] is True
    assert data["application_status"] == "open"
    assert data["application_steps"] == ["Visit the BISP Tehsil office."]
    assert data["application_url"] == "https://www.bisp.gov.pk/apply"
    assert len(searched_queries) == 1
    query, domains = searched_queries[0]
    assert "35202-1234567-1" not in query
    assert "REDACTED" not in query
    assert "PRIVATE SMS TEXT" not in query
    assert domains is None

    prompt_payload = json.dumps(openrouter_payloads[0])
    assert "<UNTRUSTED_RETRIEVED_WEB_SOURCES>" in prompt_payload
    assert "PRIVATE SMS TEXT" in prompt_payload
