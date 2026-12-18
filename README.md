# SansikS Lead Finder & Mini-CRM

Automated local business lead discovery, deterministic scoring, AI-powered digital audit & outreach generation, and a multi-user pipeline CRM built for **SansikS** (`Supportsansiks@gmail.com`).

**Live Demo:** [https://sansiks-lead-finder.vercel.app](https://sansiks-lead-finder.vercel.app)

## Tech Stack

- **Backend:** Python 3.12, Flask, Pydantic, Pandas
- **Lead Discovery:** Geoapify Places API (primary) with OpenStreetMap Nominatim & `/tmp/leads.json` fallback
- **AI Outreach:** Google Gemini API (`gemini-3.5-flash-lite` via `google-genai`) validated with `OutreachAudit`
- **Database & Auth:** Supabase Auth + PostgreSQL (`leads` table with Row Level Security) and `/tmp/leads.json` fallback cache
- **Frontend:** Vanilla HTML5, CSS3, ES6 JavaScript, Chart.js
- **Deployment:** Vercel (`vercel.json` with `@vercel/python` + `@vercel/static`)

## Key Features

- **38 Tamil Nadu Cities + Custom Search:** Alphabetical dropdown of all 38 Tamil Nadu district headquarters (`Coimbatore` default) plus `Custom City...` for searching any city.
- **Smart Category Mapping:** Preset agency niches (`Cafes`, `Clinics`, `Salons`, `Restaurants`, `Gyms`, `Boutiques`, `Real Estate`, `Hotels`, `Coaching Centers`) and keyword-matched custom categories (`theatre`, `bakery`, `pharmacy`, `hospital`, `supermarket`, `textile`, `jewel`, `electronic`, etc.) with targeted name filtering fallback.
- **Deterministic 0–100 Lead Scoring:** Pandas rule engine scoring leads by website gap (`+50`), phone availability (`+25`), high-opportunity category (`+15`), and physical address (`+10`) into `Hot`, `Warm`, and `Low Priority` tiers with interactive breakdown tooltips.
- **Structured AI Outreach Validation (Pydantic):** `schemas.py` defines the `OutreachAudit` Pydantic model (`subject_line`, `key_gap`, `suggested_package`, `pitch_body`, `follow_up_note`). `pitch_generator.py` strips markdown code fences, validates Gemini JSON via `OutreachAudit.model_validate_json(...)`, and provides deterministic niche-aware fallback templates if validation or the API fails.
- **Multi-User Supabase Auth & Row Level Security (RLS):** Lead Discovery and pitch preview work before login; saving leads, viewing Saved Leads (CRM), updating statuses (`New`, `Contacted`, `Replied`, `Won`), deleting leads, and exporting CSV (`sansiks_leads.csv`) require signing in and scope all queries/mutations strictly to the authenticated user's `user_id`.
- **Auth Modal UX:** Clean dark-theme Sign In / Create Account modal with a Confirm Password field on Sign Up (blocking mismatched passwords client-side) and show/hide SVG password eye icon toggles.
- **CRM Pipeline & Analytics:** Live KPI cards, Chart.js priority breakdown, status/priority filters, inline status updates, and Pandas CSV export.

## Project Structure

```text
sansiks-lead-finder/
├── app.py                  # Flask app, auth endpoints, discovery & RLS-gated CRM APIs
├── schemas.py              # Pydantic OutreachAudit model for AI output validation
├── lead_fetcher.py         # Geoapify Places API client + Nominatim & /tmp/leads.json fallback
├── lead_scorer.py          # Pandas deterministic 0–100 lead scoring engine
├── pitch_generator.py      # Gemini pitch & audit generator with OutreachAudit validation
├── storage.py              # Supabase Auth + user_id-scoped CRUD + /tmp/leads.json fallback
├── test_app.py             # Pytest suite (11 tests)
├── vercel.json             # Vercel @vercel/python + @vercel/static routing config
├── requirements.txt        # Python 3.12 dependencies
├── .env.example            # Required environment variable keys
├── templates/
│   └── index.html          # Main monochrome SPA template & auth modal
└── public/
    ├── favicon.svg         # Minimalist SansikS mark
    ├── style.css           # Monochrome dark theme styles
    └── app.js              # Auth state, XSS-safe DOM rendering & Chart.js
```

## Setup Instructions

1. **Create and activate a virtual environment, then install dependencies:**
   ```bash
   python -m venv .venv
   # Windows PowerShell:
   .venv\Scripts\Activate.ps1
   # macOS/Linux:
   # source .venv/bin/activate
   pip install -r requirements.txt
   ```

2. **Configure `.env`:**
   Copy `.env.example` to `.env` and populate your keys:
   ```env
   GEMINI_API_KEY=
   SUPABASE_URL=
   SUPABASE_KEY=
   GEOAPIFY_API_KEY=
   ```

3. **Run the application:**
   ```bash
   python app.py
   ```
   Open [http://127.0.0.1:5000](http://127.0.0.1:5000) in your browser.

## Running Tests

Install `pytest` if not already installed and run the test suite from the project root:

```bash
pip install pytest
pytest -v
```

The suite contains **11 passing tests** covering `GET /`, Tamil Nadu city search routes, `lead_scorer.py` tiers/breakdowns, `OutreachAudit` Pydantic validation (valid JSON, code-fence stripping, and malformed JSON fallback), and `401` / authenticated per-`user_id` CRM route isolation.

## Vercel Deployment

Push the repository to GitHub, import it into Vercel (`vercel.json` serves `public/` via `@vercel/static` and routes app/API requests to `app.py` via `@vercel/python`), and configure `GEMINI_API_KEY`, `SUPABASE_URL`, `SUPABASE_KEY`, and `GEOAPIFY_API_KEY` under **Project Settings → Environment Variables**.
