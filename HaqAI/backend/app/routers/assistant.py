from datetime import datetime, timezone
import logging
import re
import uuid
from urllib.parse import urlsplit

from fastapi import APIRouter, Depends, HTTPException, Response, status
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.dependencies import current_user
from app.models import (
    AIUsageLog,
    ChatConversation,
    ChatMessage,
    Document,
    DocumentAnalysis,
    User,
)
from app.schemas import (
    AskDastakStructuredResponse,
    AssistantChatRequest,
    AssistantChatResponse,
    AssistantResearchRetryRequest,
    AssistantOnlineSource,
    ChatConversationDetail,
    ChatConversationSummary,
    ChatMessageRead,
    DocumentAnalysisRead,
    PiperSpeechRequest,
    PiperVoicesResponse,
)
from app.services.audit import record_audit_event
from app.services.openrouter import (
    OpenRouterConfigError,
    OpenRouterError,
    OpenRouterResponseError,
    analyze_with_openrouter,
)
from app.services.domain_classifier import classify_content
from app.services.piper_tts import PiperInputError, PiperUnavailable, get_voice_status, synthesize_speech
from app.services.privacy import mask_sensitive_pii, safe_input_preview
from app.services.rate_limit import enforce_daily_quota, enforce_rate_limit
from app.services.programme_research import ProgrammeResearchOutcome, research_programme
from app.services.research import SearchProviderError, validate_https_source_url

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/assistant", tags=["assistant"])


def _to_analysis_read(analysis: DocumentAnalysis) -> DocumentAnalysisRead:
    structured = None
    if analysis.structured_response:
        structured = AskDastakStructuredResponse.model_validate(analysis.structured_response)
    return DocumentAnalysisRead(
        id=analysis.id,
        document_id=analysis.document_id,
        conversation_id=analysis.conversation_id,
        input_source=analysis.input_source,
        response_language=analysis.response_language,
        structured_response=structured,
        model_name=analysis.model_name,
        provider_name=analysis.provider_name,
        prompt_tokens=analysis.prompt_tokens,
        completion_tokens=analysis.completion_tokens,
        total_tokens=analysis.total_tokens,
        estimated_cost_usd=analysis.estimated_cost_usd,
        processing_status=analysis.processing_status,
        error_message=analysis.error_message,
        created_at=analysis.created_at,
    )


def _to_message_read(msg: ChatMessage) -> ChatMessageRead:
    return ChatMessageRead(
        id=msg.id,
        conversation_id=msg.conversation_id,
        role=msg.role,
        content=msg.content,
        document_id=msg.document_id,
        analysis_id=msg.analysis_id,
        analysis=_to_analysis_read(msg.analysis) if msg.analysis else None,
        created_at=msg.created_at,
    )


def _build_conversation_title(question: str | None, doc: Document | None) -> str:
    if question and question.strip():
        preview = safe_input_preview(question, max_len=72)
        if preview:
            return preview
    if doc:
        return f"Document: {doc.original_filename}"[:180]
    return "Ask Dastak inquiry"


def _build_safe_research_query(text: str, user_region: str | None = None) -> str:
    masked, _ = mask_sensitive_pii(text)
    masked = re.sub(r"https?://\S+|www\.\S+", " ", masked, flags=re.IGNORECASE)
    masked = re.sub(r"\b\d{4,}\b", " ", masked)
    safe_program_markers = {
        "bisp", "ehsaas", "kafalat", "hec", "peef", "kpef", "peef", "pitb", "nadra",
        "pm-youth", "kisan-card", "sehat-card", "benazir", "zakat", "naya-pakistan", "8171",
        "scholarship", "stipend", "subsidy", "financial-assistance", "recruitment", "training",
        "وظیفہ", "وظائف", "اسکالرشپ", "امداد", "سبسڈی", "کفالت", "احساس", "بینظیر", "کسان", "صحت کارڈ",
    }
    candidates: list[str] = []
    for token in re.findall(r"[A-Za-z][A-Za-z0-9-]{1,30}|[\u0600-\u06ff]{2,20}", masked):
        if token.casefold() in safe_program_markers:
            candidates.append(token)
    for match in re.finditer(
        r"\b((?:[A-Z][A-Za-z0-9&'-]*\s+){0,4}[A-Z][A-Za-z0-9&'-]*\s+(?i:scholarship|scheme|programme|program|grant|card|fund))\b",
        masked,
    ):
        phrase = " ".join(match.group(1).split())
        if len(phrase) <= 90 and not re.search(r"\b(?:CNIC|phone|account|number|private|personal)\b", phrase, re.I):
            candidates.append(phrase)
    # If the programme name is not identifiable, search only the service category markers,
    # never arbitrary document prose or a whole citizen question.
    terms = " ".join(dict.fromkeys(candidates))[:180]
    region = re.sub(r"[^A-Za-z\s-]", "", user_region or "").strip()[:40]
    pieces = [terms or "Pakistan citizen assistance programme", region, "official information application eligibility"]
    return " ".join(part for part in pieces if part).strip()[:300]


def _submitted_https_links(text: str | None) -> list[str]:
    if not text:
        return []
    found: list[str] = []
    for match in re.findall(r"https?://[^\s<>\"']+", text, flags=re.IGNORECASE):
        candidate = match.rstrip(".,;:!?)]")
        try:
            normalized, _host = validate_https_source_url(candidate)
        except ValueError:
            continue
        if normalized not in found:
            found.append(normalized)
    return found[:8]


def _classification_message(classification, language: str) -> str:
    if classification.requires_clarification:
        messages = {
            "ur": "براہِ کرم پاکستان میں سرکاری اسکیم، اسکالرشپ، نوکری، عوامی سہولت یا متعلقہ اعلان کا متن شیئر کریں تاکہ میں درست رہنمائی دے سکوں۔",
            "ps": "مهرباني وکړئ د پاکستان د حکومتي مرستې، بورس، دندې، عامه خدمت يا اړوند اعلان متن راولېږئ، څو کره لارښوونه درکړم.",
            "en": "Please share the Pakistani public-service notice, scholarship, assistance programme, recruitment notice, or related document you want help with.",
        }
    else:
        messages = {
            "ur": "میں دستک ہوں، جو پاکستان میں سرکاری اعلانات، اسکالرشپس، مالی امداد، سرکاری اسکیموں اور عوامی سہولیات سے متعلق معلومات سمجھنے میں مدد کرتا ہے۔ آپ کی فراہم کردہ تحریر بظاہر ان موضوعات سے متعلق نہیں ہے۔ براہِ کرم کوئی متعلقہ سرکاری SMS، اعلان یا دستاویز فراہم کریں۔",
            "ps": "زه دستک يم او د پاکستان د حکومتي اعلانونو، بورسونو، مالي مرستو او عامه خدمتونو په پوهېدو کې مرسته کوم. دا غوښتنه د دغو خدمتونو په اړه نه ښکاري. مهرباني وکړئ اړوند SMS يا سند راولېږئ.",
            "en": "I'm Dastak, designed to help explain government announcements, scholarships, public schemes, and citizen services in Pakistan. The content you've submitted doesn't appear to relate to these services. Please provide a relevant announcement, SMS, or public-service document.",
        }
    return messages.get(language, messages["en"])


def _research_warning(language: str, status_value: str) -> str:
    if status_value == "unavailable":
        return {
            "ur": "اس وقت آن لائن تصدیق مکمل نہیں ہو سکی۔ درخواست کی تفصیلات متعلقہ سرکاری ادارے سے ضرور چیک کریں۔",
            "ps": "اوسمهال انلاين پلټنه بشپړه نه شوه. د غوښتنلیک معلومات له اړوندې ادارې سره تایید کړئ.",
            "en": "Online verification could not be completed. Confirm application details with the responsible department.",
        }.get(language, "Online verification could not be completed.")
    return {
        "ur": "کوئی متعلقہ سرکاری صفحہ نہیں ملا۔ درخواست کا لنک اور طریقۂ کار سرکاری ادارے سے خود تصدیق کریں۔",
        "ps": "اړوند رسمي پاڼه ونه موندل شوه. د غوښتنلیک لینک او طریقه له اړوندې ادارې سره تایید کړئ.",
        "en": "No matching official page was found. Confirm the application link and procedure with the responsible department.",
    }.get(language, "No matching official page was found.")


def _supported_programme_name(name: str | None, submitted_text: str, sources: list[AssistantOnlineSource]) -> str | None:
    if not name:
        return None
    relevant_sources = [source for source in sources if source.programme_relevant]
    if not relevant_sources:
        return None
    searchable = " ".join(
        [submitted_text]
        + [source.title for source in relevant_sources]
        + [source.snippet for source in relevant_sources]
    ).casefold()
    normalized_name = re.sub(r"[^a-z0-9\u0600-\u06ff]+", " ", name.casefold()).strip()
    if not normalized_name:
        return None
    if normalized_name in re.sub(r"[^a-z0-9\u0600-\u06ff]+", " ", searchable):
        return name
    known_aliases = {
        "benazir income support programme": ("bisp", "benazir income support"),
        "benazir income support program": ("bisp", "benazir income support"),
        "benazir kafalat": ("bisp", "kafalat", "8171"),
    }
    if any(alias in searchable for alias in known_aliases.get(normalized_name, ())):
        return name
    tokens = [token for token in normalized_name.split() if token not in {"programme", "program", "scheme", "government", "official", "pakistan"}]
    matched = sum(token in searchable for token in tokens)
    if len(tokens) >= 2 and matched >= max(2, (len(tokens) * 2 + 2) // 3):
        return name
    return None


def _apply_research_evidence(
    structured: AskDastakStructuredResponse,
    outcome: ProgrammeResearchOutcome,
    classification,
    submitted_text: str,
    ocr_details: dict | None = None,
) -> AskDastakStructuredResponse:
    valid_ids = {source.id for source in outcome.sources}
    inspected_official_ids = {
        source.id for source in outcome.sources
        if source.official_domain_candidate and source.page_inspected and source.programme_relevant
    }
    online_facts = [
        item for item in structured.online_facts
        if item.source_ids and set(item.source_ids).issubset(valid_ids)
    ]
    step_ids = [source_id for source_id in structured.application_step_source_ids if source_id in inspected_official_ids]
    status_ids = [source_id for source_id in structured.application_status_source_ids if source_id in inspected_official_ids]
    document_ids = [source_id for source_id in structured.required_document_source_ids if source_id in inspected_official_ids]
    official_documents = structured.officially_required_documents if document_ids else []
    mentioned_documents = list(dict.fromkeys(structured.mentioned_unconfirmed_documents + structured.required_documents))
    application_steps = structured.application_steps if step_ids else []
    application_method = structured.application_method if step_ids else None

    if status_ids:
        application_status = structured.application_status
        application_deadline = structured.application_deadline
        opening_date = structured.opening_date
    else:
        application_status = "unable_to_verify"
        application_deadline = None
        opening_date = None

    has_conflicts = any(source.potential_conflicts for source in outcome.sources)
    if has_conflicts:
        verification_status = "conflicting_sources"
    elif inspected_official_ids:
        verification_status = "government_domain_candidate"
    elif any(not source.official_domain_candidate for source in outcome.sources):
        verification_status = "secondary_sources_only"
    else:
        verification_status = "unable_to_verify"

    warnings = list(structured.important_warnings)
    if has_conflicts:
        warnings.append("Retrieved pages report conflicting dates or amounts. Compare the linked sources and confirm the current detail with the responsible department.")
    if not inspected_official_ids:
        warnings.append(_research_warning(classification.detected_language, outcome.status))
    if _submitted_https_links(submitted_text):
        warnings.append("The link in the submitted message has not been authenticated. Open only a department link you have independently confirmed.")

    uncertainties = list(structured.uncertainties)
    if not application_steps:
        uncertainties.append("Programme-specific application steps were not confirmed by an inspected government or education source.")
    if not official_documents:
        uncertainties.append("Official document requirements were not confirmed by an inspected government or education source.")
    if application_status == "unable_to_verify":
        uncertainties.append("Current application status and official deadline could not be confirmed from the retrieved official-page content.")

    return structured.model_copy(update={
        "submitted_text": mask_sensitive_pii(submitted_text)[0][:50000],
        "ocr_status": (ocr_details or {}).get("status", "not_applicable"),
        "ocr_engine": (ocr_details or {}).get("engine"),
        "ocr_confidence": (ocr_details or {}).get("confidence"),
        "ocr_warnings": (ocr_details or {}).get("warnings", []),
        "online_research_status": outcome.status,
        "online_sources": outcome.sources,
        "online_facts": online_facts,
        "domain_classification": classification,
        "programme_name": _supported_programme_name(structured.programme_name, submitted_text, outcome.sources),
        "application_status": application_status,
        "opening_date": opening_date,
        "application_deadline": application_deadline,
        "application_status_source_ids": status_ids,
        "verification_status": verification_status,
        "last_verified_at": outcome.last_verified_at,
        "official_information_url": outcome.official_information_url,
        "application_url": outcome.application_url,
        "official_source_ids": outcome.official_source_ids,
        "secondary_source_ids": outcome.secondary_source_ids,
        "officially_required_documents": official_documents,
        "mentioned_unconfirmed_documents": mentioned_documents,
        "document_requirements_not_specified": not bool(official_documents),
        "required_document_source_ids": document_ids,
        "application_steps": application_steps,
        "application_method": application_method,
        "application_step_source_ids": step_ids,
        "official_links": _submitted_https_links(submitted_text),
        "important_warnings": list(dict.fromkeys(warnings)),
        "uncertainties": list(dict.fromkeys(uncertainties)),
    })


@router.post("/chat", response_model=AssistantChatResponse)
def chat_with_assistant(
    payload: AssistantChatRequest,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> AssistantChatResponse:
    settings = get_settings()
    enforce_rate_limit("assistant", str(user.id), limit=settings.rate_limit_requests_per_minute)
    enforce_daily_quota("ai", str(user.id), limit=settings.ai_daily_request_limit)

    question = (payload.question or "").strip() or None
    pasted_text = (payload.pasted_text or "").strip() or None

    doc: Document | None = None
    doc_text: str | None = None
    ocr_details: dict = {"status": "not_applicable", "engine": None, "confidence": None, "warnings": []}
    if payload.document_id:
        doc = db.scalar(
            select(Document).where(Document.id == payload.document_id, Document.user_id == user.id)
        )
        if not doc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
        latest_ext = doc.extractions[0] if doc.extractions else None
        extraction_metadata = latest_ext.extraction_metadata if latest_ext else None
        doc_metadata = doc.ocr_metadata or {}
        ocr_details = {
            "status": latest_ext.processing_status if latest_ext else doc.processing_status,
            "engine": latest_ext.ocr_engine if latest_ext and latest_ext.ocr_engine else doc.ocr_engine,
            "confidence": latest_ext.confidence if latest_ext and latest_ext.confidence is not None else doc.ocr_confidence,
            "warnings": (extraction_metadata or {}).get("warnings") or doc_metadata.get("warnings") or [],
        }
        doc_text = (
            (latest_ext.reviewed_text if latest_ext and latest_ext.reviewed_text is not None else None)
            or (latest_ext.raw_text if latest_ext else None)
            or doc.extracted_text
        )
        if not doc_text or not doc_text.strip():
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="This document has no extracted text yet. Please edit or provide text before submitting.",
            )

    combined_doc_text = "\n\n".join(part for part in (doc_text, pasted_text) if part) or None
    if not question and not combined_doc_text:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Please provide a question, pasted SMS/announcement, or uploaded document.",
        )

    conversation: ChatConversation | None = None
    if payload.conversation_id:
        conversation = db.scalar(
            select(ChatConversation).where(
                ChatConversation.id == payload.conversation_id,
                ChatConversation.user_id == user.id,
            )
        )
        if not conversation:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")
    else:
        conversation = ChatConversation(
            user_id=user.id,
            title=_build_conversation_title(question or pasted_text, doc),
            preferred_language=payload.preferred_language.value,
            document_id=doc.id if doc else None,
        )
        db.add(conversation)
        db.flush()

    masked_question, q_redacted = mask_sensitive_pii(question) if question else (None, [])
    masked_doc_text, d_redacted = mask_sensitive_pii(combined_doc_text) if combined_doc_text else (None, [])
    redacted_categories = list(dict.fromkeys(q_redacted + d_redacted))
    source_text = "\n\n".join(part for part in (masked_question, masked_doc_text) if part)
    classification = classify_content(source_text)
    prior_user_context = "\n".join(
        message.content for message in conversation.messages[-6:] if message.role == "user"
    )
    if classification.requires_clarification and prior_user_context:
        contextual_classification = classify_content(f"{prior_user_context}\n{source_text}")
        if contextual_classification.is_supported:
            classification = contextual_classification

    preview_source = question or combined_doc_text or ""
    analysis = DocumentAnalysis(
        user_id=user.id,
        document_id=doc.id if doc else None,
        conversation_id=conversation.id,
        input_source=payload.input_source,
        input_preview=safe_input_preview(preview_source),
        response_language=payload.preferred_language.value,
        model_name=settings.openrouter_model if classification.is_supported else None,
        processing_status="generating" if classification.is_supported else "completed",
    )
    db.add(analysis)
    db.flush()

    history = [
        {"role": msg.role, "content": msg.content}
        for msg in conversation.messages[-6:]
        if msg.role in ("user", "assistant")
    ]
    user_region = user.user_locations[0].location.name if user.user_locations else None
    result = None
    if classification.is_supported and not classification.requires_clarification:
        try:
            research_query = _build_safe_research_query(f"{prior_user_context}\n{source_text}", user_region)
            outcome = research_programme(research_query, settings)
        except (SearchProviderError, ValueError) as exc:
            logger.info("Automatic Ask Dastak research unavailable (%s)", type(exc).__name__)
            outcome = ProgrammeResearchOutcome("unavailable", [], None, None, None, [], [], None)

        try:
            result = analyze_with_openrouter(
                question=masked_question,
                document_text=masked_doc_text,
                preferred_language=payload.preferred_language.value,
                user_region=user_region,
                history=history,
                online_context=outcome.prompt_context,
                settings=settings,
            )
        except OpenRouterConfigError as exc:
            analysis.processing_status = "failed"
            analysis.error_message = str(exc)[:500]
            db.add(AIUsageLog(user_id=user.id, analysis_id=analysis.id, provider="openrouter", model_name=settings.openrouter_model, status="failed", error_code="config_error"))
            record_audit_event(db, "assistant.chat_failed", user_id=user.id, resource_type="analysis", resource_id=str(analysis.id), metadata={"reason": "config_error"})
            db.commit()
            raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
        except (OpenRouterResponseError, OpenRouterError) as exc:
            analysis.processing_status = "failed"
            analysis.error_message = str(exc)[:500]
            db.add(AIUsageLog(user_id=user.id, analysis_id=analysis.id, provider="openrouter", model_name=settings.openrouter_model, status="invalid_response" if isinstance(exc, OpenRouterResponseError) else "failed", error_code=type(exc).__name__))
            record_audit_event(db, "assistant.chat_failed", user_id=user.id, resource_type="analysis", resource_id=str(analysis.id), metadata={"reason": type(exc).__name__})
            db.commit()
            raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc

        structured = _apply_research_evidence(
            result.structured,
            outcome,
            classification,
            combined_doc_text or pasted_text or question or "",
            ocr_details,
        )
    else:
        summary = _classification_message(classification, payload.preferred_language.value)
        structured = AskDastakStructuredResponse(
            summary=summary,
            what_it_means=summary,
            submitted_text=mask_sensitive_pii(combined_doc_text or pasted_text or question or "")[0][:50000],
            ocr_status=ocr_details["status"],
            ocr_engine=ocr_details["engine"],
            ocr_confidence=ocr_details["confidence"],
            ocr_warnings=ocr_details["warnings"],
            detected_language=classification.detected_language,
            domain_classification=classification,
            online_research_status="not_requested",
        )

    analysis.structured_response = structured.model_dump(mode="json")
    if result:
        analysis.model_name = result.model_name
        analysis.provider_name = result.provider_name
        analysis.prompt_tokens = result.prompt_tokens
        analysis.completion_tokens = result.completion_tokens
        analysis.total_tokens = result.total_tokens
        analysis.estimated_cost_usd = result.cost_usd
    analysis.processing_status = "completed"

    # Store masked citizen prompt in chat message so raw CNIC/bank numbers aren't duplicated unnecessarily
    user_display_content = masked_question or (
        f"Uploaded document: {doc.original_filename}" if doc else safe_input_preview(masked_doc_text or "", 500)
    )
    user_msg = ChatMessage(
        conversation_id=conversation.id,
        user_id=user.id,
        role="user",
        content=user_display_content,
        document_id=doc.id if doc else None,
    )
    assistant_msg = ChatMessage(
        conversation_id=conversation.id,
        user_id=user.id,
        role="assistant",
        content=structured.summary,
        document_id=doc.id if doc else None,
        analysis_id=analysis.id,
    )
    conversation.preferred_language = payload.preferred_language.value
    conversation.updated_at = datetime.now(timezone.utc)

    db.add(user_msg)
    db.add(assistant_msg)
    if result:
        db.add(AIUsageLog(
            user_id=user.id,
            analysis_id=analysis.id,
            provider="openrouter",
            model_name=result.model_name,
            actual_provider=result.provider_name,
            prompt_tokens=result.prompt_tokens,
            completion_tokens=result.completion_tokens,
            total_tokens=result.total_tokens,
            cost_usd=result.cost_usd,
            latency_ms=result.latency_ms,
            status="success",
        ))
    record_audit_event(
        db,
        "assistant.chat_completed",
        user_id=user.id,
        resource_type="analysis",
        resource_id=str(analysis.id),
        metadata={
            "model_name": result.model_name,
            "total_tokens": result.total_tokens,
            "input_source": payload.input_source,
            "pii_redacted_categories": redacted_categories,
        },
    )
    db.commit()
    db.refresh(user_msg)
    db.refresh(assistant_msg)
    db.refresh(analysis)

    return AssistantChatResponse(
        conversation_id=conversation.id,
        user_message=_to_message_read(user_msg),
        assistant_message=_to_message_read(assistant_msg),
        analysis=_to_analysis_read(analysis),
        pii_redacted_categories=redacted_categories,
    )


@router.get("/tts/voices", response_model=PiperVoicesResponse)
def list_piper_voices(
    user: User = Depends(current_user),
) -> PiperVoicesResponse:
    settings = get_settings()
    enforce_rate_limit("assistant_tts_status", str(user.id), limit=settings.rate_limit_requests_per_minute)
    return get_voice_status(settings)


@router.post("/tts", response_class=FileResponse)
def generate_piper_speech(
    payload: PiperSpeechRequest,
    user: User = Depends(current_user),
) -> Response:
    settings = get_settings()
    enforce_rate_limit("assistant_tts", str(user.id), limit=settings.rate_limit_requests_per_minute)
    enforce_daily_quota("ai", str(user.id), limit=settings.ai_daily_request_limit)
    try:
        audio_path = synthesize_speech(
            payload.text,
            language=payload.language,
            voice_id=payload.voice_id,
            settings=settings,
        )
    except PiperInputError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    except PiperUnavailable as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    return FileResponse(
        audio_path,
        media_type="audio/wav",
        filename="dastak-speech.wav",
        content_disposition_type="inline",
        headers={"Cache-Control": "private, no-store", "X-Content-Type-Options": "nosniff", "X-Dastak-TTS": "Piper"},
    )


@router.post("/research/retry", response_model=DocumentAnalysisRead)
def retry_assistant_research(
    payload: AssistantResearchRetryRequest,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> DocumentAnalysisRead:
    settings = get_settings()
    enforce_rate_limit("assistant_research_retry", str(user.id), limit=settings.rate_limit_requests_per_minute)
    enforce_daily_quota("ai", str(user.id), limit=settings.ai_daily_request_limit)
    analysis = db.scalar(
        select(DocumentAnalysis).where(
            DocumentAnalysis.id == payload.analysis_id,
            DocumentAnalysis.user_id == user.id,
        )
    )
    if not analysis or not analysis.structured_response:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Analysis not found")
    existing = AskDastakStructuredResponse.model_validate(analysis.structured_response)
    classification = existing.domain_classification
    if not classification or not classification.is_supported:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Only supported citizen-assistance analyses can be researched.")
    query_source = payload.query or " ".join(part for part in (existing.programme_name, existing.department, existing.summary) if part)
    query = _build_safe_research_query(query_source)
    try:
        outcome = research_programme(query, settings)
    except (SearchProviderError, ValueError) as exc:
        logger.info("Ask Dastak research retry unavailable (%s)", type(exc).__name__)
        outcome = ProgrammeResearchOutcome("unavailable", [], None, None, None, [], [], None)

    if outcome.status in {"unavailable", "no_results"}:
        warning = _research_warning(analysis.response_language, outcome.status)
        prior_sources = bool(existing.online_sources)
        if prior_sources:
            warning = f"{warning} Previously retrieved source information is shown with its original retrieval date; it was not refreshed."
        refreshed = existing.model_copy(update={
            "online_research_status": outcome.status,
            "important_warnings": list(dict.fromkeys(existing.important_warnings + [warning])),
            "uncertainties": list(dict.fromkeys(existing.uncertainties + (["Previously retrieved source information was not refreshed and may be out of date."] if prior_sources else []))),
        })
        analysis.structured_response = refreshed.model_dump(mode="json")
        analysis.processing_status = "completed"
        db.commit()
        db.refresh(analysis)
        return _to_analysis_read(analysis)

    refreshed = existing
    try:
        ai_result = analyze_with_openrouter(
            question=query,
            document_text=f"Programme context to verify: {existing.programme_name or existing.department or ''}. {existing.summary} {existing.what_it_means}",
            preferred_language=analysis.response_language,
            online_context=outcome.prompt_context,
            settings=settings,
        )
        refreshed = ai_result.structured.model_copy(update={
            "submitted_text": existing.submitted_text,
            "ocr_status": existing.ocr_status,
            "ocr_engine": existing.ocr_engine,
            "ocr_confidence": existing.ocr_confidence,
            "ocr_warnings": existing.ocr_warnings,
            "detected_language": existing.detected_language,
            "domain_classification": classification,
        })
        analysis.model_name = ai_result.model_name
        analysis.provider_name = ai_result.provider_name
        analysis.prompt_tokens = ai_result.prompt_tokens
        analysis.completion_tokens = ai_result.completion_tokens
        analysis.total_tokens = ai_result.total_tokens
        analysis.estimated_cost_usd = ai_result.cost_usd
        db.add(AIUsageLog(user_id=user.id, analysis_id=analysis.id, provider="openrouter", model_name=ai_result.model_name, actual_provider=ai_result.provider_name, prompt_tokens=ai_result.prompt_tokens, completion_tokens=ai_result.completion_tokens, total_tokens=ai_result.total_tokens, cost_usd=ai_result.cost_usd, latency_ms=ai_result.latency_ms, status="success"))
    except (OpenRouterConfigError, OpenRouterError) as exc:
        logger.info("Ask Dastak research retry could not refresh explanation (%s)", type(exc).__name__)
        # A new source set with no model refresh must never inherit source IDs
        # from the old set; S1 may now refer to a different page.
        refreshed = existing.model_copy(update={
            "online_facts": [], "application_steps": [], "application_method": None,
            "application_step_source_ids": [], "application_status_source_ids": [],
            "required_document_source_ids": [], "officially_required_documents": [],
            "application_url": None, "official_information_url": None,
            "official_source_ids": [], "secondary_source_ids": [],
            "application_status": "unable_to_verify", "application_deadline": None,
            "opening_date": None, "last_verified_at": None,
        })

    updated = _apply_research_evidence(
        refreshed,
        outcome,
        classification,
        existing.submitted_text or "",
        {
            "status": existing.ocr_status or "not_applicable",
            "engine": existing.ocr_engine,
            "confidence": existing.ocr_confidence,
            "warnings": existing.ocr_warnings,
        },
    )
    analysis.structured_response = updated.model_dump(mode="json")
    analysis.processing_status = "completed"
    db.commit()
    db.refresh(analysis)
    return _to_analysis_read(analysis)


@router.get("/conversations", response_model=list[ChatConversationSummary])
def list_conversations(
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[ChatConversationSummary]:
    convs = list(
        db.scalars(
            select(ChatConversation)
            .where(ChatConversation.user_id == user.id)
            .order_by(ChatConversation.updated_at.desc())
            .limit(50)
        )
    )
    return [ChatConversationSummary.model_validate(c) for c in convs]


@router.get("/conversations/{conversation_id}", response_model=ChatConversationDetail)
def get_conversation(
    conversation_id: uuid.UUID,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> ChatConversationDetail:
    conv = db.scalar(
        select(ChatConversation).where(
            ChatConversation.id == conversation_id,
            ChatConversation.user_id == user.id,
        )
    )
    if not conv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")

    return ChatConversationDetail(
        id=conv.id,
        title=conv.title,
        preferred_language=conv.preferred_language,
        document_id=conv.document_id,
        created_at=conv.created_at,
        updated_at=conv.updated_at,
        messages=[_to_message_read(m) for m in conv.messages],
    )


@router.delete("/conversations/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_conversation(
    conversation_id: uuid.UUID,
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> Response:
    conv = db.scalar(
        select(ChatConversation).where(
            ChatConversation.id == conversation_id,
            ChatConversation.user_id == user.id,
        )
    )
    if not conv:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Conversation not found")
    db.delete(conv)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
