# Dastak Phase 2 Deployment Guide

Dastak uses a split production topology:
- **Frontend (`frontend/`)** → Vercel (Next.js 15)
- **Database & Private File Storage** → Supabase (PostgreSQL + `citizen-documents` Storage bucket)
- **Backend (`backend/`)** → Dedicated Python ASGI hosting (Render, Railway, Fly.io, Cloud Run, or Docker VM)

Do **not** deploy the Python FastAPI + OCR backend inside Vercel serverless functions; PyMuPDF, OpenCV, PaddleOCR, and Tesseract require native system libraries and stateful/container execution.

---

## 1. Clerk Configuration

1. Create a Clerk application at https://dashboard.clerk.com.
2. Enable email and/or phone sign-up methods appropriate for Pakistan citizens.
3. Configure paths/redirects in Clerk Dashboard:
   - Sign-in URL: `/login`
   - Sign-up URL: `/register`
   - Fallback redirect after sign-in / sign-up: `/ask-dastak`
   - Allowed redirect URLs: your production Vercel domain (e.g., `https://dastak.example.com/*`), never `localhost` in production.
4. Collect credentials from **API Keys**:
   - `NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY` (`pk_live_...` in production)
   - `CLERK_SECRET_KEY` (`sk_live_...` in production)
   - `CLERK_ISSUER` (your Clerk Frontend API / Issuer URL, e.g., `https://clerk.your-domain.com`)
5. Create a Clerk Webhook endpoint in **Webhooks**:
   - Endpoint URL: `https://<your-backend-domain>/api/v1/webhooks/clerk`
   - Subscribe to events: `user.created`, `user.updated`, `user.deleted`
   - Copy the Signing Secret (`whsec_...`) to `CLERK_WEBHOOK_SECRET`.

---

## 2. Supabase Configuration

1. Create a Supabase project.
2. **Database Connection**:
   - Copy the PostgreSQL connection string from **Project Settings → Connect**.
   - Use SQLAlchemy psycopg3 driver prefix: `postgresql+psycopg://...`
   - **Recommended pooling**:
     - For standard long-running ASGI containers with moderate concurrency: use Session Pooler (`:5432`) with `DB_USE_NULL_POOL=false`, `DB_POOL_SIZE=5`, `DB_MAX_OVERFLOW=10`.
     - For Transaction Pooler / PgBouncer (`:6543`): set `DB_USE_NULL_POOL=true` (also auto-enabled when `:6543/` is in `DATABASE_URL`).
3. **Run Migrations**:
   ```bash
   cd backend
   DATABASE_URL="postgresql+psycopg://..." alembic upgrade head
   ```
   Verify `0001_phase1_foundation` (locations seed) and `0002_phase2_clerk_documents_ai` are applied.
4. **Private Storage Bucket**:
   - In **Storage**, create a bucket named `citizen-documents` with **Public bucket = OFF** (private).
   - Ensure no anonymous or public `SELECT` RLS policy exists on `storage.objects` for `citizen-documents`.
   - Copy `SUPABASE_URL` and `SUPABASE_SERVICE_ROLE_KEY` into **backend environment variables only**. Never expose `SUPABASE_SERVICE_ROLE_KEY` to Vercel/browser variables.

---

## 3. FastAPI Backend Deployment

Deploy `backend/` using `infrastructure/backend.Dockerfile` (which installs `tesseract-ocr`, `tesseract-ocr-eng`, `tesseract-ocr-urd`, `tesseract-ocr-pus`, and Python dependencies).

### Production Startup Command
```bash
alembic upgrade head && uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000} --proxy-headers
```

### Required Backend Environment Variables
- `APP_ENV=production`
- `FRONTEND_URL=https://<your-vercel-domain>`
- `BACKEND_URL=https://<your-backend-domain>`
- `BACKEND_CORS_ORIGINS=https://<your-vercel-domain>`
- `DATABASE_URL=postgresql+psycopg://...`
- `REDIS_URL=redis://...` (managed Redis e.g. Upstash/Redis Cloud for multi-worker rate limiting)
- `CLERK_ISSUER=https://...`
- `CLERK_SECRET_KEY=sk_live_...`
- `CLERK_WEBHOOK_SECRET=whsec_...`
- `SUPABASE_URL=https://<project-ref>.supabase.co`
- `SUPABASE_SERVICE_ROLE_KEY=<service-role-key>`
- `SUPABASE_STORAGE_BUCKET=citizen-documents`
- `OPENROUTER_API_KEY=sk-or-v1-...`
- `OPENROUTER_MODEL=openai/gpt-4o-mini` (or your chosen OpenRouter model)
- `OPENROUTER_BASE_URL=https://openrouter.ai/api/v1`
- `OPENROUTER_APP_NAME=Dastak`

### Health & Readiness Checks
- Liveness probe: `GET /api/v1/health` → `200 OK`
- Readiness probe: `GET /api/v1/health/ready` → `200 OK` when PostgreSQL and private Supabase Storage bucket checks pass (`503` if degraded).

---

## 4. Vercel Frontend Deployment

1. Import the repository in Vercel and set **Root Directory** to `frontend`.
2. Framework preset: **Next.js** (Build command: `npm run build`).
3. Configure Vercel Environment Variables (no `localhost` URLs):
   - `NEXT_PUBLIC_API_URL=https://<your-backend-domain>/api/v1`
   - `NEXT_PUBLIC_CLERK_PUBLISHABLE_KEY=pk_live_...`
   - `CLERK_SECRET_KEY=sk_live_...`
   - `NEXT_PUBLIC_CLERK_SIGN_IN_URL=/login`
   - `NEXT_PUBLIC_CLERK_SIGN_UP_URL=/register`
   - `NEXT_PUBLIC_CLERK_SIGN_IN_FALLBACK_REDIRECT_URL=/ask-dastak`
   - `NEXT_PUBLIC_CLERK_SIGN_UP_FALLBACK_REDIRECT_URL=/ask-dastak`
4. Deploy and verify:
   - `/login` and `/register` load Clerk UI.
   - Visiting `/ask-dastak` or `/dashboard` signed out redirects to sign-in.
   - Signing in persists session across reloads and `GET /api/v1/auth/me` returns the synced user.
   - Uploading a test image/PDF succeeds privately and triggers extraction + OpenRouter explanation.
