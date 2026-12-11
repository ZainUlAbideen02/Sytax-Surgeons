# Dastak Deployment Guide

Dastak uses a web frontend, a FastAPI backend, and Supabase for authentication, PostgreSQL, and private file storage. Deploy the OCR backend to a Python container or other persistent ASGI host; do not put OCR processing into a frontend serverless function.

This guide describes configuration. It does not mean that any external service has been connected or tested. Use credentials from your own provider dashboards and verify each live service separately.

## 1. Configure Supabase

The configured project URL is:

~~~text
https://djmprrlvlmlireqleewl.supabase.co
~~~

Set that URL as both NEXT_PUBLIC_SUPABASE_URL and backend SUPABASE_URL.

### Authentication

1. In the Supabase Dashboard, enable the authentication methods you intend to support (for example, email/password).
2. Configure the site's production URL and allowed redirect URLs for the deployed frontend. Include local development URLs only for development.
3. Configure email confirmation and password recovery redirect behavior for the application routes.
4. Obtain the project's publishable key for NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY.
5. Obtain a server-side secret key for SUPABASE_SECRET_KEY. Keep it in the backend's secret store only. Never prefix it with NEXT_PUBLIC_ or include it in frontend build/runtime environment.

The backend must validate Supabase access tokens cryptographically using the project's configured signing keys and expected claims. Do not rely on the frontend's session state as API authorization.

### PostgreSQL

1. Obtain the database connection string from the Supabase Dashboard. Supply it as DATABASE_URL; use the SQLAlchemy psycopg driver form expected by the backend (typically postgresql+psycopg://...).
2. Select a connection mode suitable for the backend host. Follow Supabase's current guidance for direct, session-pooler, or transaction-pooler connections and configure SQLAlchemy pooling accordingly.
3. Review all pending Alembic revisions and confirm the target database before applying them:
   ~~~powershell
   cd backend
   alembic upgrade head
   ~~~
4. Confirm the migration completed against the intended Supabase database. A local SQLite migration or unit test is not a live Supabase check.

Revision `0005_supabase_rls` enables row-level security only when it runs on PostgreSQL with Supabase's `auth.uid()` function available. It adds owner policies for citizen records, public reads for active categories and verified opportunities, administrator-only opportunity management, and owner-scoped policies for the `citizen-documents` storage path. Review the migration against the target database before applying it. Its downgrade removes only its own policies and leaves RLS enabled, which is fail-closed.

### Initial administrator

New Supabase identities are synchronized to `public.users` on their first authenticated backend request and receive the `citizen` role. To grant the first administrator, create and confirm the account, sign in once so synchronization completes, then use the Supabase SQL Editor with a privileged operator account to update the exact identity:

~~~sql
UPDATE public.users
SET role = 'admin'
WHERE supabase_user_id = 'SUPABASE_AUTH_USER_UUID'
  AND email = 'confirmed-address@example.com';
~~~

Check that exactly one row was updated. Never grant roles through browser metadata or user-editable profile fields.

Do not overwrite or reset an existing database to install the application.

Revision `0006_locations_census_2023` adds 136 districts and 591 tehsil-level locations under the five PBS 2023 census areas. AJK and Gilgit-Baltistan remain at their top-level locations because the checked-in source does not include their district and tehsil lists. This is a dated census baseline, not a live current-boundary registry; see [location data coverage](LOCATION_DATA.md) for source, counts, and limits.

### Private Storage

1. Create the citizen-documents bucket and leave **public access disabled**.
2. Revision `0005_supabase_rls` adds owner-scoped Storage policies for `users/{internal_user_id}/documents/...`. Keep uploads and downloads routed through the backend, which checks ownership before using the server-only key.
3. Do not add anonymous public read access or put the server-only key in the browser.
4. Configure SUPABASE_STORAGE_BUCKET=citizen-documents and the backend-only SUPABASE_SECRET_KEY.
5. Verify a real upload, private download, and deletion only against a controlled test object. Do not use a citizen's actual document for smoke tests.

## 2. Configure backend services

Set these values in the backend host's secret/configuration store:

| Variable | Purpose |
| --- | --- |
| SUPABASE_URL | Supabase project URL |
| SUPABASE_SECRET_KEY | Server-side Supabase API key; never send to the browser |
| DATABASE_URL | PostgreSQL connection string |
| SUPABASE_STORAGE_BUCKET | Private bucket name, normally citizen-documents |
| OPENROUTER_API_KEY | Backend-only key for AI explanations |
| OPENROUTER_BASE_URL | OpenRouter API base URL |
| OPENROUTER_MODEL | Configured model slug |
| TAVILY_API_KEY | Backend-only key for web research |
| REDIS_URL | Redis connection URL when shared rate-limit/quota storage is used |
| FRONTEND_URL | Public frontend origin for redirects/provider metadata |

Also set APP_ENV, BACKEND_URL, and BACKEND_CORS_ORIGINS if required by the backend configuration. Allow only the deployed frontend origin in production CORS policy.

For Docker Compose, the root `.env` supplies public frontend build values and non-secret Compose overrides. The backend, Celery worker, and Beat scheduler load database and provider settings from `backend/.env`; copy [`backend/.env.example`](../backend/.env.example) there, then choose a database and fill provider credentials from your dashboards. The configured runtime file supplies the Supabase database URL, but this has not been connectivity-tested. Compose takes `REDIS_URL` from the root `.env` or defaults it to the Redis service. Explicit Compose values such as `APP_ENV` and `FRONTEND_URL` override matching entries in `backend/.env`. Empty credential values are deliberate: do not substitute guessed credentials. Store production values in the hosting provider's secret manager.

## 3. Configure frontend

Set the following variables for the frontend. The Supabase values below are public configuration; do not add backend-only secrets:

- NEXT_PUBLIC_SUPABASE_URL
- NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY
- NEXT_PUBLIC_API_URL

For local development, place only these browser-safe variables in frontend/.env.local. Set them at build time for production Next.js builds. Keep SUPABASE_SECRET_KEY, DATABASE_URL, OPENROUTER_API_KEY, and TAVILY_API_KEY out of the frontend environment and build context.

## 4. Build and run

Install the OCR backend from backend/requirements.txt and use infrastructure/backend.Dockerfile for a container build. The Docker image includes Tesseract with English, Urdu, and Pashto data. For local Windows development, install Tesseract separately if OCR fallback is needed.

For local development, follow the commands in the repository [README](../README.md). Create both the root `.env` and `backend/.env` from their example files before starting Compose. The root file feeds public frontend values and non-secret Compose overrides. `backend/.env` feeds the API, research worker, and Beat scheduler. Set `DATABASE_URL` there to the intended target and review it before migrating. The Compose PostgreSQL service is an optional fallback; the checked-in backend example leaves the database value blank so the target must be selected deliberately.

Do not deploy automatically from these instructions. Apply migrations only after reviewing the target database and pending revisions.

## 5. Validate local code and live services separately

Run local backend checks:

~~~powershell
cd backend
pytest -m "not integration" -v
~~~

Run frontend checks:

~~~powershell
cd frontend
npm run typecheck
npm run lint
npm run build
~~~

Live-service probes are separate:

~~~powershell
cd backend
pytest -m integration -v
~~~

Integration probes may skip when their credentials are absent. A skipped probe is not evidence of connectivity. Record a Supabase database, Storage, OpenRouter, or Tavily integration as verified only if the corresponding check reached that service and passed.

When deploying, verify the frontend redirects and Supabase email flows, protected API requests, a private upload/download/delete cycle, OCR extraction, AI analysis, and research source attribution with controlled test data. Do not claim a check passed unless it actually ran successfully.
