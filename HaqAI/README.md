# Dastak

Dastak is an independent, Pakistan-first citizen assistance platform. It helps people understand public announcements and messages, find assistance opportunities, and keep track of useful information. It is not a government department and does not submit applications on a user's behalf.

## What the platform is for

- **Ask Dastak:** Explain pasted announcements, SMS messages, and uploaded images or PDFs. OCR text can be reviewed and edited before analysis.
- **Automatic research and audio:** Supported notices are researched through Tavily after backend domain classification. Source-backed application steps and local Piper speech controls appear with the result.
- **Introduction onboarding:** First-time visitors see the supplied Dastak MP4, with captions, a skip option, and replay controls.
- **Discover schemes:** Search opportunities by category and region, with source and verification information shown where available.
- **Personal workspace:** Keep conversations, document analyses, profile preferences, and saved opportunities associated with the signed-in account.
- **Verification workflow:** Give authorized administrators a place to review opportunity details and sources before publishing them.

Information may be incomplete or out of date. Dastak must identify unknowns and distinguish document text, source-confirmed facts, secondary information, and AI interpretation. A scheme should not be described as open or officially verified without supporting evidence.

## Architecture

- **frontend/** — Next.js App Router, TypeScript, Tailwind CSS, Supabase Auth client, and the browser-facing API client.
- **backend/** — FastAPI, Pydantic, SQLAlchemy, and Alembic. It owns protected APIs, authorization, database access, private file operations, OCR, AI requests, and research-provider calls.
- **Supabase** — Authentication, PostgreSQL, and private Storage. The frontend uses only the publishable key. The Supabase secret key is backend-only.
- **AI and research providers** — OpenRouter is called from FastAPI for structured explanations. Tavily is called through the backend search-provider boundary; retrieved pages remain attributed to their source.
- **Document processing** — PyMuPDF extracts PDF text; PaddleOCR is the primary image/scanned-page engine where available, with Tesseract as fallback.
- **Speech** — Piper runs locally in the backend. Compose images download Fasih Urdu PK, Aegis Female Urdu PK, and Lessac English models at build time; model binaries are not stored in Git and are not downloaded per request.
- **Redis** — Shared rate-limit and quota state when configured.
- **infrastructure/** — Container build files. **docs/** — [architecture](docs/ARCHITECTURE.md) and [deployment](docs/DEPLOYMENT.md) notes.

## Requirements

- Node.js 22 or newer (the current Supabase JavaScript client packages require Node 22).
- Python 3.11 or 3.12.
- Tesseract installed locally for OCR fallback (the backend container includes English, Urdu, and Pashto language packs).
- A Supabase project and credentials for the services you intend to exercise.
- OpenRouter credentials for live AI analysis.
- Tavily credentials for live web research.

The repository's .env.example includes the configured Supabase project URL, but credential fields are intentionally blank. No live service connection is implied by the example configuration.

## Local setup

Keep backend secrets out of frontend/.env.local.

1. Copy .env.example to a root .env for Docker Compose, if using Compose. Fill in only the credentials you have.
2. Create frontend/.env.local with only:
   - NEXT_PUBLIC_SUPABASE_URL
   - NEXT_PUBLIC_SUPABASE_PUBLISHABLE_KEY
   - NEXT_PUBLIC_SUPABASE_GOOGLE_ENABLED (set to `true` after enabling Google in Supabase Auth)
   - NEXT_PUBLIC_API_URL
3. For Compose, copy backend/.env.example to backend/.env and fill in backend-only credentials. Compose loads this file into the API, Celery worker, and Celery Beat containers. When running FastAPI directly, use backend/.env or export settings in that shell. Never put SUPABASE_SECRET_KEY, OPENROUTER_API_KEY, or TAVILY_API_KEY in a NEXT_PUBLIC_ variable or the frontend env file.
4. Configure the private citizen-documents Storage bucket and the database as described in the [deployment guide](docs/DEPLOYMENT.md).

The .env.example values for API keys and DATABASE_URL are blank because they must come from your own dashboards. Do not invent or commit them.

### Backend

~~~powershell
cd backend
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --port 8000
~~~

For a bare-host Piper setup, install the three configured models once after installing `backend/requirements.txt`:

~~~powershell
python -m piper_tts.download_voices --data-dir models/piper ur_PK-fasih-medium ur_PK-aegis_female-medium en_US-lessac-medium
~~~

Then set `PIPER_ENABLED=true` and keep `PIPER_VOICE_DIR=./models/piper`. Docker Compose builds already include the models and enable Piper by default.

### Frontend

~~~powershell
cd frontend
npm install
npm run dev
~~~

Open http://localhost:3000 for the web app and http://localhost:8000/docs for FastAPI's OpenAPI page.

### Docker Compose

Compose includes local PostgreSQL and Redis services, plus a Celery worker and Beat scheduler for controlled research ingestion and account-deletion outbox work. The API, worker, and Beat read `DATABASE_URL`, Supabase, OpenRouter, and Tavily settings from `backend/.env`; the configured runtime file supplies the Supabase database URL, but no live connection is implied. `REDIS_URL` comes from the root `.env` override or defaults to the Compose Redis service. Local Postgres remains an optional fallback if you set `DATABASE_URL` to that container deliberately. The root `.env` is also used for public frontend build values and other non-secret Compose overrides. Local Postgres does not replace Supabase Auth or Storage.

~~~powershell
docker compose up --build
~~~

For production frontend builds, provide the public Supabase URL, publishable key, and API URL at image build time as required by Next.js. Never pass backend secrets to the frontend build.

## Database migrations

Review the pending Alembic revisions and target database before applying schema changes. Then, from backend/, apply migrations with:

~~~powershell
alembic upgrade head
~~~

A successful local SQLite or unit-test migration does not prove that the configured Supabase PostgreSQL database was reached. Do not run migrations against a production database until the target and migration effects have been reviewed.

## Tests and checks

Run backend tests that do not require live external services:

~~~powershell
cd backend
pytest -m "not integration" -v
~~~

Live-service probes are separately marked and may skip when credentials are missing:

~~~powershell
cd backend
pytest -m integration -v
~~~

A skipped integration test is not a successful connection check. Report a live service as verified only after its probe actually runs and passes against that service.

Frontend checks:

~~~powershell
cd frontend
npm run typecheck
npm run lint
npm run build
~~~

These commands check the local code and build. They do not confirm that Supabase, OpenRouter, Tavily, or private Storage is configured correctly.

## Configuration and deployment

See [docs/DEPLOYMENT.md](docs/DEPLOYMENT.md) for Supabase Auth redirects, database/storage setup, server-only secrets, and deployment checks. See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for system boundaries and trust rules, and [docs/LOCATION_DATA.md](docs/LOCATION_DATA.md) for the dated district and tehsil coverage.
