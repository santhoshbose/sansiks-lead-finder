# SansikS Lead Finder & Mini-CRM

Automated local business lead discovery, deterministic scoring, AI-powered digital audit & outreach generation, and a lightweight pipeline CRM built for **SansikS** (`Supportsansiks@gmail.com`).

## Tech Stack

- **Backend:** Python 3.12, Flask, Pydantic, Pandas
- **Lead Discovery:** Geoapify Places API (primary) with OpenStreetMap Nominatim & `/tmp/leads.json` fallback
- **AI Outreach:** Google Gemini API (`gemini-3.5-flash-lite` via `google-genai`)
- **Database:** Supabase PostgreSQL (`leads` table) with `/tmp/leads.json` fallback cache
- **Frontend:** Vanilla HTML5, CSS3, ES6 JavaScript, Chart.js
- **Deployment:** Vercel (`vercel.json` + `@vercel/python`)

## Key Features

- **38 Tamil Nadu Cities + Custom Search:** Alphabetical dropdown of all 38 Tamil Nadu district headquarters (`Coimbatore` default) plus `Custom City...` for searching any city.
- **Smart Category Mapping:** Preset agency niches (`Cafes`, `Clinics`, `Salons`, `Restaurants`, `Gyms`, `Boutiques`, `Real Estate`, `Hotels`, `Coaching Centers`) and keyword-matched custom categories (`theatre`, `bakery`, `pharmacy`, `hospital`, `supermarket`, `textile`, `jewel`, `electronic`, etc.) with targeted name filtering fallback.
- **Deterministic 0–100 Lead Scoring:** Pandas rule engine scoring leads by website gap (`+50`), phone availability (`+25`), high-opportunity category (`+15`), and physical address (`+10`) into `Hot`, `Warm`, and `Low Priority` tiers with interactive breakdown tooltips.
- **AI Audit & Outreach Modal:** Generates a recommended SansikS package, tailored offer, 3-point digital gap audit, and editable Email (`mailto:`) & WhatsApp (`wa.me/`) drafts with automatic schema validation and fallback templates.
- **CRM Pipeline & Analytics:** Live KPI cards, Chart.js priority breakdown, status/priority filters, inline status updates (`New`, `Contacted`, `Replied`, `Won`), and Pandas CSV export (`sansiks_leads.csv`).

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

## Vercel Deployment

Push the repository to GitHub, import it into Vercel (`vercel.json` routes all traffic to `app.py` via `@vercel/python`), and configure `GEMINI_API_KEY`, `SUPABASE_URL`, `SUPABASE_KEY`, and `GEOAPIFY_API_KEY` under **Project Settings → Environment Variables**.
