from datetime import datetime, timezone
import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException, Response, status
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
    AssistantOnlineSource,
    ChatConversationDetail,
    ChatConversationSummary,
    ChatMessageRead,
    DocumentAnalysisRead,
)
from app.services.audit import record_audit_event
from app.services.openrouter import (
    OpenRouterConfigError,
    OpenRouterError,
    OpenRouterResponseError,
    analyze_with_openrouter,
)
from app.services.privacy import mask_sensitive_pii, safe_input_preview
from app.services.rate_limit import enforce_daily_quota, enforce_rate_limit
from app.services.research import SearchProviderError, SourceCandidate, TavilySearchProvider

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


def _retrieve_online_sources(
    *,
    query: str | None,
    enabled: bool,
    settings,
) -> tuple[str, list[AssistantOnlineSource], str | None]:
    if not enabled:
        return "not_requested", [], None
    if not query or not query.strip():
        return "not_run_missing_question", [], None

    try:
        candidates = TavilySearchProvider(settings).search(
            query[:300],
            max_results=5,
            include_domains=["gov.pk", "edu.pk"],
        )
    except SearchProviderError as exc:
        logger.info("Optional Ask Dastak online research unavailable (%s)", type(exc).__name__)
        return "unavailable", [], None
    except ValueError as exc:
        logger.info("Optional Ask Dastak online research rejected (%s)", type(exc).__name__)
        return "unavailable", [], None

    if not candidates:
        return "no_results", [], None

    sources: list[AssistantOnlineSource] = []
    prompt_lines: list[str] = []
    for index, candidate in enumerate(candidates[:5], start=1):
        source_id = f"S{index}"
        source = AssistantOnlineSource(
            id=source_id,
            title=candidate.title[:500],
            url=candidate.url,
            domain=candidate.domain,
            source_classification=candidate.source_classification[:64],
            official_domain_candidate=candidate.official_domain_candidate,
            retrieved_at=candidate.retrieved_at,
            snippet=candidate.content[:2400],
        )
        sources.append(source)
        domain_label = (
            "government/education-domain candidate (heuristic; not a verification)"
            if candidate.official_domain_candidate
            else "not classified as a government or education domain"
        )
        prompt_lines.extend(
            [
                f"[{source_id}] {source.title}",
                f"URL: {source.url}",
                f"Domain: {source.domain} ({domain_label})",
                f"Retrieved excerpt: {source.snippet}",
                "",
            ]
        )
    return "results_found", sources, "\n".join(prompt_lines)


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
    if payload.document_id:
        doc = db.scalar(
            select(Document).where(Document.id == payload.document_id, Document.user_id == user.id)
        )
        if not doc:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
        latest_ext = doc.extractions[0] if doc.extractions else None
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
    online_status, online_sources, online_context = _retrieve_online_sources(
        query=masked_question,
        enabled=payload.include_online_research,
        settings=settings,
    )

    preview_source = question or combined_doc_text or ""
    analysis = DocumentAnalysis(
        user_id=user.id,
        document_id=doc.id if doc else None,
        conversation_id=conversation.id,
        input_source=payload.input_source,
        input_preview=safe_input_preview(preview_source),
        response_language=payload.preferred_language.value,
        model_name=settings.openrouter_model,
        processing_status="generating",
    )
    db.add(analysis)
    db.flush()

    history = [
        {"role": msg.role, "content": msg.content}
        for msg in conversation.messages[-6:]
        if msg.role in ("user", "assistant")
    ]
    user_region = user.user_locations[0].location.name if user.user_locations else None

    try:
        result = analyze_with_openrouter(
            question=masked_question,
            document_text=masked_doc_text,
            preferred_language=payload.preferred_language.value,
            user_region=user_region,
            history=history,
            online_context=online_context,
            settings=settings,
        )
    except OpenRouterConfigError as exc:
        analysis.processing_status = "failed"
        analysis.error_message = str(exc)[:500]
        db.add(
            AIUsageLog(
                user_id=user.id,
                analysis_id=analysis.id,
                provider="openrouter",
                model_name=settings.openrouter_model,
                status="failed",
                error_code="config_error",
            )
        )
        record_audit_event(
            db,
            "assistant.chat_failed",
            user_id=user.id,
            resource_type="analysis",
            resource_id=str(analysis.id),
            metadata={"reason": "config_error"},
        )
        db.commit()
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except (OpenRouterResponseError, OpenRouterError) as exc:
        analysis.processing_status = "failed"
        analysis.error_message = str(exc)[:500]
        db.add(
            AIUsageLog(
                user_id=user.id,
                analysis_id=analysis.id,
                provider="openrouter",
                model_name=settings.openrouter_model,
                status="invalid_response" if isinstance(exc, OpenRouterResponseError) else "failed",
                error_code=type(exc).__name__,
            )
        )
        record_audit_event(
            db,
            "assistant.chat_failed",
            user_id=user.id,
            resource_type="analysis",
            resource_id=str(analysis.id),
            metadata={"reason": type(exc).__name__},
        )
        db.commit()
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc

    valid_source_ids = {source.id for source in online_sources}
    online_facts = [
        fact
        for fact in result.structured.online_facts
        if fact.source_ids and set(fact.source_ids).issubset(valid_source_ids)
    ]
    structured = result.structured.model_copy(
        update={
            "online_research_status": online_status,
            "online_sources": online_sources,
            "online_facts": online_facts,
        }
    )
    analysis.structured_response = structured.model_dump(mode="json")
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
        content=result.structured.summary,
        document_id=doc.id if doc else None,
        analysis_id=analysis.id,
    )
    conversation.preferred_language = payload.preferred_language.value
    conversation.updated_at = datetime.now(timezone.utc)

    db.add(user_msg)
    db.add(assistant_msg)
    db.add(
        AIUsageLog(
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
        )
    )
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
