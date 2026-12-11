# Dastak

Dastak is a Pakistan-first, citizen-focused platform for understanding public assistance notices, SMS messages, scholarships, subsidies, and government opportunities. It is an independent information platform and does not represent a government department.

Phase 2 implements real Clerk authentication, Supabase PostgreSQL persistence, private citizen document storage in Supabase Storage, a real PDF/OCR extraction pipeline (PyMuPDF, OpenCV, PaddleOCR, Tesseract fallback), and the OpenRouter-powered **Ask Dastak** assistant with structured explanations.

Live internet research and automated official source verification belong to Phase 3 and are intentionally not simulated in Phase 2.

## Architecture

- `frontend/` — Next.js 15, TypeScript, Tailwind CSS, shadcn/ui components, Clerk SDK (`@clerk/nextjs`), TanStack Query, React Hook Form, Zod.
- `backend/` — FastAPI, SQLAlchemy, Alembic, PyJWT (Clerk JWKS verification), Svix (Clerk webhook verification), PyMuPDF + OpenCV + PaddleOCR/Tesseract OCR, HTTPX OpenRouter & Supabase Storage clients.
- `infrastructure/` — Dockerfiles for the frontend and FastAPI/OCR backend.
- `docs/` — [Architecture](docs/ARCHITECTURE.md) and [Deployment Guide](docs/DEPLOYMENT.md).

## Prerequisites

- Node.js 20+
- Python 3.11 or 3.12
- Tesseract OCR binary (optional locally if PaddleOCR is installed, recommended as fallback; included automatically in `infrastructure/backend.Dockerfile` with `eng`, `urd`, and `pus` language packs)
- Clerk account (Publishable Key, Secret Key, Issuer/JWKS URL, Webhook Signing Secret)
- Supabase project (PostgreSQL connection string, Project URL, Service-Role Key, private bucket `citizen-documents`)
- OpenRouter API key

## Environment setup

1. Copy `.env.example` to `.env` in the repository root (and/or `backend/.env` and `frontend/.env.local`).
2. Fill in your Clerk, Supabase, and OpenRouter credentials. Never commit `.env` or expose `SUPABASE_SERVICE_ROLE_KEY`, `CLERK_SECRET_KEY`, or `OPENROUTER_API_KEY` to browser code.

## Run locally

### Backend

```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

### Frontend

```bash
cd frontend
npm install
npm run dev
```

Open `http://localhost:3000` for the web app and `http://localhost:8000/docs` for the FastAPI OpenAPI documentation.

## API endpoints (v1)

### Health & Authentication
- `GET /api/v1/health` — Liveness check
- `GET /api/v1/health/ready` — Readiness check (PostgreSQL, Supabase Storage, Clerk, OpenRouter config)
- `GET /api/v1/auth/me` — Current authenticated Clerk user profile (synced to PostgreSQL)
- `POST /api/v1/webhooks/clerk` — Svix-verified Clerk user lifecycle webhook (`user.created`, `user.updated`, `user.deleted`)

### Profile & Locations
- `GET /api/v1/profile` — Authenticated user profile
- `PUT /api/v1/profile` — Update display name and preferred language (`ur`, `ps`, `en`)
- `GET /api/v1/locations` — Pakistan location hierarchy
- `PUT /api/v1/profile/location` — Update home region preference

### Documents & OCR
- `POST /api/v1/documents/upload` — Validate file signature/size, store privately in Supabase Storage (`citizen-documents`), and extract text
- `GET /api/v1/documents` — List authenticated user's documents
- `GET /api/v1/documents/{document_id}` — Document metadata (owner-isolated)
- `GET /api/v1/documents/{document_id}/content` — Backend-mediated private document preview/download
- `GET /api/v1/documents/{document_id}/download-url` — Short-lived signed URL for private storage
- `GET /api/v1/documents/{document_id}/extraction` — Latest OCR/PDF extraction result
- `PUT /api/v1/documents/{document_id}/extraction` — Save user-reviewed/edited extracted text
- `DELETE /api/v1/documents/{document_id}` — Delete document from Supabase Storage and PostgreSQL

### Ask Dastak Assistant
- `POST /api/v1/assistant/chat` — Mask sensitive PII, send inquiry/document text to OpenRouter, validate structured JSON response, persist conversation and AI usage log
- `GET /api/v1/assistant/conversations` — List user's conversations
- `GET /api/v1/assistant/conversations/{conversation_id}` — Conversation message history with structured analyses
- `DELETE /api/v1/assistant/conversations/{conversation_id}` — Delete conversation

## Database migrations

```bash
cd backend
alembic upgrade head
```

## Tests & verification

Backend unit tests (and optional live-service integration tests when credentials are configured):

```bash
cd backend
pytest -v
```

Frontend typecheck, lint, and production build:

```bash
cd frontend
npm run typecheck
npm run lint
npm run build
```
