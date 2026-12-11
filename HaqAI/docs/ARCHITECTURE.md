# Dastak Architecture (Phase 2)

## System Boundaries

- **Frontend (`frontend/`)**: Next.js 15 App Router deployed to Vercel. Uses `@clerk/nextjs` for registration, login, session management, and route protection (`middleware.ts`), TanStack Query for server state, and React Hook Form + Zod for profile/preference validation. Never holds `SUPABASE_SERVICE_ROLE_KEY`, `CLERK_SECRET_KEY` (client-side), or `OPENROUTER_API_KEY`.
- **Backend (`backend/`)**: FastAPI deployed on Python-compatible container/ASGI hosting. Owns Clerk JWT cryptographic verification, Svix webhook verification, PostgreSQL persistence, private Supabase Storage access, file signature validation, OCR/PDF extraction, PII masking, rate limiting, and OpenRouter AI orchestration.
- **Database (`Supabase PostgreSQL`)**: System of record for users, profiles, locations, document metadata, extractions, conversations, chat messages, structured analyses, AI usage logs, and audit events. Binary document bytes are never stored in PostgreSQL.
- **Object Storage (`Supabase Storage`)**: Private bucket `citizen-documents` (`public: false`) accessed exclusively by the backend using the service-role key, with unpredictable per-user paths (`users/{user_id}/documents/{uuid}/{uuid}.{ext}`) and short-lived signed URLs or backend-mediated streaming.
- **Redis**: Fixed-window rate limiting and daily upload/AI request quotas (with safe in-memory fallback for local single-process environments without Redis).

## Authentication & Authorization (Clerk)

1. Clerk is the single authentication and identity provider. No passwords or password hashes are stored in the Dastak database (`password_hash` removed in migration `0002_phase2_clerk_documents_ai`).
2. Frontend routes `/dashboard` and `/ask-dastak` are protected by Clerk middleware and client session guards.
3. Every private API request sends a Clerk session Bearer JWT (`Authorization: Bearer <token>`).
4. FastAPI (`app/security.py`) verifies RS256 signatures against Clerk's JWKS (`{CLERK_ISSUER}/.well-known/jwks.json` or `CLERK_JWKS_URL`) with thread-safe TTL caching and automatic refresh on `kid` rotation, validating `exp`, `nbf`, `iss`, and optional `aud`.
5. `app/dependencies.py` extracts `sub` (Clerk user ID) strictly from the verified token — never from request bodies — and idempotently synchronizes the user row in PostgreSQL, linking pre-existing Phase 1 accounts by verified email when `clerk_user_id` is null so existing profiles and location preferences are preserved.
6. `POST /api/v1/webhooks/clerk` verifies Svix signatures (`svix-id`, `svix-timestamp`, `svix-signature`) against `CLERK_WEBHOOK_SECRET` for `user.created`, `user.updated`, and `user.deleted` events.
7. Role foundations (`citizen`, `admin`, `super_admin`) are enforced in backend dependencies (`require_roles`).

## Document Upload & OCR Pipeline

1. **Validation (`app/services/storage.py`)**: Checks size (`<= MAX_UPLOAD_SIZE_MB`), MIME/extension consistency, actual file magic bytes (`%PDF-`, PNG, JPEG, WebP), image decodability (Pillow), PDF unlock status, and page count (`<= MAX_PDF_PAGES`).
2. **Private Storage**: Uploads validated bytes to private Supabase Storage bucket `citizen-documents`.
3. **Extraction (`app/services/ocr.py`)**:
   - **PDFs**: Extracts embedded text per page via PyMuPDF (`fitz`). Pages without sufficient embedded text are rendered at 220 DPI and routed through the image OCR pipeline.
   - **Images**: Preprocessed with OpenCV (upscaling small screenshots, grayscale, bilateral denoising, CLAHE contrast enhancement), then processed with **PaddleOCR** (primary) and **Tesseract** (`pytesseract`, fallback).
   - **Honesty & Review**: Computes confidence scores and script-based language hints (`ur`, `ps`, `en`, `mixed`). Low-confidence extractions or missing Urdu/Pashto host tessdata trigger explicit user warnings, and citizens can review and edit extracted text (`PUT /api/v1/documents/{id}/extraction`) before sending it to the AI.

## Ask Dastak AI Pipeline (OpenRouter)

1. **PII Redaction (`app/services/privacy.py`)**: Before calling OpenRouter, Pakistani CNICs, mobile numbers, IBANs, bank account numbers, and emails are replaced with `[REDACTED_*]` placeholders while preserving document meaning.
2. **Prompt-Injection Defense (`app/services/openrouter.py`)**: Supplied text is wrapped in `<UNTRUSTED_DOCUMENT_TEXT>` and `<CITIZEN_QUESTION>` delimiters. The system prompt instructs the model to treat uploaded content as untrusted data, explain in the user's chosen language (`ur`, `ps`, `en`), distinguish `extracted_facts` from `ai_inferred_notes` and `uncertainties`, and never fabricate scheme rules or claim official verification/application submission.
3. **Structured Validation & Telemetry**: Responses are parsed and strictly validated against `AskDastakStructuredResponse` via Pydantic. Token counts, model/provider metadata, latency, and costs (when provided by OpenRouter) are recorded in `document_analyses` and `ai_usage_logs`.

## Security & Auditability

- Every document and conversation query scopes by `user_id == current_user.id` and returns `404` for unauthorized IDs to prevent IDOR enumeration.
- Audit events (`audit_events`) record lifecycle actions without logging document contents, CNICs, tokens, or API keys.
- Citizens can delete both uploaded documents (removing objects from Supabase Storage and metadata from PostgreSQL) and conversation history at any time.

## Phase 2 Boundaries

- Live web research, automated official portal verification, and public scheme directory ingestion belong to Phase 3 and are not simulated in Phase 2.
