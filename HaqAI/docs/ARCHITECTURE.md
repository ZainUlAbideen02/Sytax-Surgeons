# Dastak Architecture

Dastak is an independent citizen-information service for Pakistan. It helps people understand public notices and discover assistance opportunities. It is not a government department, does not make eligibility decisions, and does not submit applications.

## System boundaries

- **Next.js frontend (frontend/)**: Renders the public site and signed-in user experiences. Supabase Auth manages browser sessions. The frontend sends the access token to FastAPI for protected API calls. Browser code may contain the Supabase URL and publishable key; it must never contain the Supabase secret key, OpenRouter key, or Tavily key.
- **FastAPI backend (backend/)**: Owns API authorization, database operations, upload validation, private Storage operations, OCR, OpenRouter requests, Tavily search, and administrative role checks. Provider secrets stay on the backend.
- **Supabase Auth**: Handles registration, email verification, login, session refresh, logout, and password recovery. The application database must associate application users with the verified Supabase identity.
- **Supabase PostgreSQL**: Stores profiles and preferences, conversations/messages, document metadata and extraction records, opportunities/categories/coverage, sources and verification records, saved opportunities, and role data as provided by the schema and migrations.
- **Supabase Storage**: Holds citizen uploads in the private citizen-documents bucket. File bytes are not public and should not be stored in PostgreSQL.
- **OpenRouter**: Receives only backend-mediated analysis requests. Responses are validated against the structured response schema before being returned or saved.
- **Tavily**: Used behind a dedicated search-provider abstraction. Search results retain URL, source metadata, retrieval time, and source classification; they are evidence for review and are not automatic publication approval.
- **OCR tools**: PyMuPDF extracts embedded PDF text. Scanned PDF pages and images use PaddleOCR where available and Tesseract fallback. Extracted text should remain reviewable by the user.
- **Redis**: Optional shared backing store for rate limits and quotas. In-memory fallback, if used by the running configuration, is appropriate only for a single process and is not shared across workers.
- **Background work**: OCR currently runs synchronously in the document upload request. Celery is not configured in this phase; deploy the backend on a persistent ASGI host and account for OCR processing timeouts until a job queue is introduced.

## Authentication and authorization

1. Supabase Auth is the sole authentication provider; do not maintain a parallel password store.
2. The frontend uses NEXT_PUBLIC_SUPABASE_URL and NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY. It sends the Supabase access token as a Bearer token to protected FastAPI endpoints.
3. FastAPI verifies the token signature and claims using the Supabase project's configured signing keys/JWKS or another supported, cryptographically verified Supabase mechanism. It validates issuer, audience, expiration, and not-before claims as applicable to the configured signing algorithm.
4. Backend identity and role decisions come from the verified token and trusted database records. Never authorize based on a user ID supplied in a request body or query parameter.
5. Role checks for administrative operations are enforced by FastAPI even when the frontend hides admin controls.
6. Password reset, email verification, and session refresh are Supabase Auth flows. The backend does not receive user passwords.

The exact token verification method must match the Supabase project's configured JWT signing keys. Do not disable signature verification or accept unsigned tokens.

## Data and privacy

- Use foreign keys, ownership constraints, timestamps, and indexes for user-owned and searchable records.
- Scope private conversation, document, and saved-opportunity queries to the verified user. Return a non-enumerating response for records the caller cannot access.
- Keep the citizen document bucket private. Validate file size, type, extension, and content signature before upload; use ownership checks for previews, downloads, and deletion.
- Prefer short-lived signed URLs or backend-mediated downloads. Do not make citizen documents public.
- Do not log access tokens, API keys, raw uploaded text, or sensitive identifiers. Keep audit events to action metadata.
- Apply Row Level Security where clients can access database/storage rows directly. Service-side access must still enforce authorization; a secret key is not a substitute for authorization checks.
- Collect and retain only the data required by the service's published retention policy.

## Ask Dastak pipeline

1. The user submits text or uploads a supported PDF/image. The backend validates and stores the file privately, then extracts text.
2. The user can review and edit extracted text before analysis.
3. The backend treats user-provided and extracted content as untrusted input, keeps it separate from system instructions, and protects against prompt injection.
4. The backend sends the request to OpenRouter with a timeout and bounded retries, validates the structured response, and records usage metadata when the provider returns it.
5. The response distinguishes what the submitted document says, source-confirmed information, AI interpretation, and unknowns. It must not invent eligibility rules, dates, official links, or application outcomes.

## Opportunity discovery and research

- Opportunity details should include category, real geographic coverage, eligibility information, required documents, benefits, application procedure, official sources, and verification state where known.
- Federal coverage and regional coverage are separate data. A user's home location and the region they are exploring are separate controls.
- The location seed includes the PBS 2023 census hierarchy for Punjab, Sindh, Khyber Pakhtunkhwa, Balochistan, and ICT. AJK and Gilgit-Baltistan remain at their top-level locations because the checked-in source does not include their district and tehsil lists. Treat the seeded hierarchy as a dated census baseline, not a live current-boundary registry; see [location data coverage](LOCATION_DATA.md).
- The UI should show deadline and active status only when supported by sufficiently current evidence. Unknown or conflicting information remains visibly uncertain.
- Tavily results are candidate sources. Prefer official government departments, public institutions, and official welfare organizations. Preserve source metadata and flag conflicts.
- Do not automatically publish an unverified search result or describe a secondary source as official.

## Migrations and live services

Alembic revisions define application database changes. Inspect revisions before applying them to an existing database and preserve existing records. Local unit tests can validate application behavior but do not prove connectivity to Supabase, Storage, OpenRouter, or Tavily. A live connection is confirmed only by a successful live-service check using valid credentials.
