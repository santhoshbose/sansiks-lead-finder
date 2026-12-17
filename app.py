"""Flask application & REST API for SansikS Lead Finder & Mini-CRM."""

from __future__ import annotations

import json
import logging

import pandas as pd
from dotenv import load_dotenv
from flask import Flask, Response, jsonify, render_template, request

from lead_fetcher import fetch_leads, get_last_fetch_meta
from lead_scorer import score_leads
from pitch_generator import build_mailto_url, build_whatsapp_url, generate_pitch
from storage import (
    VALID_STATUSES,
    get_lead_by_id,
    get_leads,
    update_lead_pitch,
    update_lead_status,
    upsert_leads,
)

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

app = Flask(
    __name__,
    static_folder="public",
    static_url_path="",
    template_folder="templates",
)


def _compute_crm_metrics(all_leads: list[dict]) -> tuple[dict, dict]:
    """Calculate top-level CRM KPI stats and priority distribution."""
    total = len(all_leads)
    hot = sum(1 for lead in all_leads if lead.get("priority") == "Hot")
    warm = sum(1 for lead in all_leads if lead.get("priority") == "Warm")
    low = sum(1 for lead in all_leads if lead.get("priority") == "Low Priority")
    pitches_ready = sum(
        1 for lead in all_leads if lead.get("recommended_package") or lead.get("email_body")
    )
    contacted_or_won = sum(
        1 for lead in all_leads if lead.get("status") in ("Contacted", "Replied", "Won")
    )

    stats = {
        "total": total,
        "hot": hot,
        "pitches_ready": pitches_ready,
        "contacted_or_won": contacted_or_won,
    }
    priority_distribution = {
        "Hot": hot,
        "Warm": warm,
        "Low Priority": low,
    }
    return stats, priority_distribution


@app.route("/", methods=["GET"])
def index():
    """Render the SansikS single-page application."""
    return render_template("index.html")


@app.route("/api/search-leads", methods=["POST"])
def api_search_leads():
    """Discover local leads via Overpass, score with Pandas, and upsert to storage."""
    payload = request.get_json(silent=True) or {}
    city = str(payload.get("city") or "").strip()
    category = str(payload.get("category") or "").strip()

    if not city or not category:
        return jsonify({"error": "Both 'city' and 'category' are required."}), 400

    try:
        raw_leads = fetch_leads(city, category)
        fetch_meta = get_last_fetch_meta()
        is_fallback = fetch_meta.get("source") == "fallback" or any(
            bool(item.get("is_fallback")) for item in raw_leads
        )
        fallback_message = fetch_meta.get("fallback_message") or next(
            (item.get("fallback_message") for item in raw_leads if item.get("fallback_message")),
            None,
        )

        scored_leads = score_leads(raw_leads)
        saved_leads = upsert_leads(scored_leads)

        return jsonify(
            {
                "leads": saved_leads,
                "source": "fallback" if is_fallback else "live",
                "fallback_message": fallback_message,
                "count": len(saved_leads),
            }
        ), 200
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except Exception as exc:
        logger.exception("Unexpected error in /api/search-leads")
        return jsonify({"error": f"Failed to search leads: {exc}"}), 500


@app.route("/api/generate-pitch", methods=["POST"])
def api_generate_pitch():
    """Generate a tailored SansikS pitch & mini-audit for a lead and persist it."""
    payload = request.get_json(silent=True) or {}
    lead_id = str(payload.get("lead_id") or "").strip()
    fallback_lead = payload.get("lead") if isinstance(payload.get("lead"), dict) else None

    lead = get_lead_by_id(lead_id) if lead_id else None
    if lead is None and fallback_lead is not None:
        lead = fallback_lead

    if lead is None:
        return jsonify({"error": "Lead not found."}), 404

    try:
        pitch_data = generate_pitch(lead)
        updated_lead = update_lead_pitch(lead_id, pitch_data) if lead_id else None
        if updated_lead is None:
            updated_lead = {**lead, **pitch_data}

        whatsapp_url = build_whatsapp_url(
            updated_lead.get("phone") or "",
            pitch_data.get("whatsapp_message") or "",
        )
        mailto_url = build_mailto_url(
            pitch_data.get("email_subject") or "",
            pitch_data.get("email_body") or "",
        )

        return jsonify(
            {
                "lead": updated_lead,
                "pitch": pitch_data,
                "whatsapp_url": whatsapp_url,
                "mailto_url": mailto_url,
            }
        ), 200
    except Exception as exc:
        logger.exception("Unexpected error in /api/generate-pitch")
        return jsonify({"error": f"Failed to generate pitch: {exc}"}), 500


@app.route("/api/leads", methods=["GET"])
def api_get_leads():
    """Return saved leads (optionally filtered) along with CRM KPIs and priority counts."""
    status_filter = request.args.get("status")
    priority_filter = request.args.get("priority")

    try:
        all_leads = get_leads()
        stats, priority_distribution = _compute_crm_metrics(all_leads)

        filtered = all_leads
        if status_filter and status_filter.strip().lower() != "all":
            target_status = status_filter.strip().lower()
            filtered = [r for r in filtered if (r.get("status") or "").lower() == target_status]
        if priority_filter and priority_filter.strip().lower() != "all":
            target_priority = priority_filter.strip().lower()
            filtered = [r for r in filtered if (r.get("priority") or "").lower() == target_priority]

        return jsonify(
            {
                "leads": filtered,
                "stats": stats,
                "priority_distribution": priority_distribution,
            }
        ), 200
    except Exception as exc:
        logger.exception("Unexpected error in /api/leads")
        return jsonify({"error": f"Failed to fetch saved leads: {exc}"}), 500


@app.route("/api/leads/<lead_id>/status", methods=["PATCH"])
def api_update_lead_status(lead_id: str):
    """Validate and persist a CRM pipeline status transition."""
    payload = request.get_json(silent=True) or {}
    new_status = str(payload.get("status") or "").strip()

    if new_status not in VALID_STATUSES:
        return (
            jsonify(
                {
                    "error": f"Invalid status '{new_status}'. Must be one of {', '.join(VALID_STATUSES)}."
                }
            ),
            400,
        )

    try:
        updated = update_lead_status(lead_id, new_status)
        if updated is None:
            return jsonify({"error": "Lead not found."}), 404
        return jsonify({"lead": updated}), 200
    except Exception as exc:
        logger.exception("Unexpected error updating lead status")
        return jsonify({"error": f"Failed to update status: {exc}"}), 500


@app.route("/api/export-csv", methods=["GET"])
def api_export_csv():
    """Export saved CRM leads to a downloadable CSV powered by Pandas."""
    status_filter = request.args.get("status")
    priority_filter = request.args.get("priority")

    try:
        leads = get_leads(status=status_filter, priority=priority_filter)
        columns = [
            "id",
            "name",
            "category",
            "city",
            "address",
            "phone",
            "website",
            "score",
            "priority",
            "status",
            "recommended_package",
            "suggested_offer",
            "audit_points",
            "email_subject",
            "email_body",
            "whatsapp_message",
            "score_breakdown",
            "created_at",
        ]

        if leads:
            df = pd.DataFrame(leads)
            for col in columns:
                if col not in df.columns:
                    df[col] = ""
            df = df[columns].copy()
            df["audit_points"] = df["audit_points"].apply(
                lambda x: " | ".join(x) if isinstance(x, list) else (x or "")
            )
            df["score_breakdown"] = df["score_breakdown"].apply(
                lambda x: json.dumps(x) if isinstance(x, dict) else (x or "")
            )
        else:
            df = pd.DataFrame(columns=columns)

        csv_content = df.to_csv(index=False)
        return Response(
            csv_content,
            status=200,
            mimetype="text/csv; charset=utf-8",
            headers={"Content-Disposition": "attachment; filename=sansiks_leads.csv"},
        )
    except Exception as exc:
        logger.exception("Unexpected error exporting CSV")
        return jsonify({"error": f"Failed to export CSV: {exc}"}), 500


if __name__ == "__main__":
    app.run(debug=True, port=5000)
