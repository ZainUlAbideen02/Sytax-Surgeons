# Dastak — Venturethon 2026 Speaker Notes

## Before presenting: confirm these items

- **Official event theme:** The public NETRONiX Hack n' Connect page confirms Venturethon's prototype focus but does not publish an event theme. Do not claim theme alignment until the organizer confirms the official wording. Source: https://www.netronixgiki.com/
- **Judging criteria:** The six headings in slide 12 use the names supplied in the project brief. Confirm their exact punctuation and order against the official rulebook before presenting.
- **Project chronology:** Repository inspection shows what exists in this snapshot, not when each component was created. Confirm which components predate the event and which work was completed during it. This deck makes no claim that existing code was built during Venturethon.
- **Team details:** “Syntax Surgeons” is taken from the repository folder/team context. Replace member placeholders with the registered team member names.
- **Live services:** The repository configures OpenRouter, Tavily, Supabase, PostgreSQL, and private storage paths. This presentation review did not test those live services or credentials. Treat external-provider behavior as configuration-dependent.

## Slide-by-slide notes

### 1. Meet Dastak
Dastak is an independent citizen-assistance platform for Pakistan. It helps users understand public notices and find assistance opportunities. It does not approve benefits or submit applications. The screen is an actual local app capture. Add registered member names and verify the official theme before the pitch.

### 2. The information landscape
Public opportunity information can appear as SMS, PDFs, websites, and social posts. Dastak addresses the effort to locate, interpret, and verify those details. No statistic is asserted because the repository contains no prevalence study or customer survey.

### 3. The citizen journey
Explain the common design problem: a message arrives, details are fragmented, requirements are hard to interpret, and the next action is uncertain. Avoid presenting this as a measured funnel or claiming a quantified number of missed applications.

### 4. The solution
Walk through input, OCR, user review, structured explanation, optional research, and next-step guidance. The backend separates extracted facts, source-supported facts, AI inferences, and unknowns. A search result does not establish programme authenticity, current status, eligibility, or approval.

### 5. What exists now
Features marked “in the repository” are visible in the codebase. A local recording summary reports a generated assistant response, a source-search result set, and a captured Tesseract fallback run using a fictional notice. The Discover screenshot shows filters and a listing from a local capture; do not quote its programme details as current advice. Live integrations still depend on valid service configuration. Piper code exists, but `PIPER_ENABLED` defaults to false. Mobile apps, notifications, broader language coverage, queues, and caching are future plans. Do not describe these as shipped.

### 6. Technical implementation
The frontend uses Next.js, TypeScript, and Tailwind CSS. FastAPI handles protected APIs, authorization, database and storage access, OCR, provider calls, and admin checks. PyMuPDF extracts embedded PDF text; PaddleOCR is primary for image/scanned content where available, with Tesseract fallback. OpenRouter responses are validated against a structured Pydantic schema. Tavily results retain source metadata; official-domain pages can be inspected, but a domain alone is not verification. Supabase provides Auth, PostgreSQL, and private Storage; Redis is optional. PII masking covers common Pakistan-specific CNIC, phone, IBAN/account, and email patterns before external AI calls; it is not a guarantee that every sensitive detail is found. OCR is synchronous today; Celery is not configured in this phase.

### 7. Originality
Position the distinction as the combination of document understanding, opportunity discovery, source evidence, and structured next steps. Do not say that no comparable service exists unless separate market research supports it.

### 8. Real-world usefulness
Describe students, households, farmers, job seekers, small businesses, and citizens with limited digital literacy as target audiences and use cases. Expected benefits are plausible product goals, not measured outcomes. No user count, adoption figure, customer interview, or impact percentage is claimed.

### 9. Accessibility
The assistant supports Urdu, English, and Pashto response choices; users can upload images/PDFs and edit extracted text. Piper TTS exists in code but is disabled unless configured. The project has no formal accessibility audit in the inspected materials. Do not claim WCAG conformance or full UI localization.

### 10. UI / UX
The left capture shows a fictional notice and its OCR/explanation flow. The right capture shows source search where results are visibly marked as unverified research candidates. The capture contains a programme query and should be presented only as a UI example, not as current scholarship advice. The repository contains no timed usability study or performance benchmark, so no time-saving percentage is stated.

### 11. Potential to scale
The location seed is a PBS 2023 baseline covering Punjab, Sindh, Khyber Pakhtunkhwa, Balochistan, and Islamabad Capital Territory. The checked-in dataset keeps AJK and Gilgit-Baltistan at top-level locations without district/tehsil detail. Treat current administrative coverage as a limitation, not a live boundary service. Background analysis, source refreshes, caching, monitoring, more languages, mobile access, and partnerships are proposed enhancements.

### 12. Six judging criteria and close
The six criterion labels match the headings provided in the user brief: Technical Implementation; Originality; Real-world Usefulness; Accessibility; UI / UX; Potential to Scale. Confirm exact wording with the event rulebook. Close with the project boundary: Dastak explains and guides; the responsible agency decides.

## Capture and evidence notes

- Screenshots were extracted from the checked-in `video-production/raw/*.webm` recordings at 1920 × 1080. The `02-ask-flow` recording explicitly uses `fictional-demo-notice.png`; its interface labels it fictional and identifies Tesseract as fallback OCR.
- The source-search capture labels results as unverified candidates and advises checking manually. Search results are not presented as official verification.
- The current repository includes tests covering assistant/OpenRouter, OCR and storage, research ingestion, opportunities, auth/migrations, profiles, account deletion, and health. The tests were inspected but not run for this deck task.
- Never use a real citizen document, account, phone number, address, or personal upload in a live demonstration. The captured notice is fictional.
