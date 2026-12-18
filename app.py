"""Flask application & REST API for SansikS Lead Finder & Mini-CRM."""

from __future__ import annotations

import json
import logging
from typing import Any

import pandas as pd
from dotenv import load_dotenv
from flask import Flask, Response, jsonify, make_response, render_template, request

from lead_fetcher import fetch_leads, get_last_fetch_meta
from lead_scorer import score_leads
from pitch_generator import build_mailto_url, build_whatsapp_url, generate_pitch
from storage import (
    VALID_STATUSES,
    auth_sign_in,
    auth_sign_out,
    auth_sign_up,
    delete_lead,
    get_lead_by_id,
    get_leads,
    save_lead,
    update_lead,
    update_lead_pitch,
    update_lead_status,
    verify_access_token,
)

load_dotenv()

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger(__name__)

AUTH_COOKIE_NAME = "sb_access_token"

app = Flask(
    __name__,
    static_folder="public",
    static_url_path="",
    template_folder="templates",
)


def _extract_access_token() -> str | None:
    """Read Bearer token from Authorization header or fallback session cookie."""
    auth_header = (request.headers.get("Authorization") or "").strip()
    if auth_header.lower().startswith("bearer "):
        token = auth_header[7:].strip()
        if token:
            return token
    cookie_token = (request.cookies.get(AUTH_COOKIE_NAME) or "").strip()
    return cookie_token or None


def _get_authenticated_user() -> dict[str, Any] | None:
    """Verify the current caller via Supabase Auth and return user info + token."""
    token = _extract_access_token()
    if not token:
        return None
    return verify_access_token(token)


def _auth_required_response():
    return jsonify({"error": "Authentication required. Please sign in."}), 401


def _set_auth_cookie(response: Response, token: str | None) -> Response:
    if token:
        response.set_cookie(
            AUTH_COOKIE_NAME,
            token,
            httponly=True,
            samesite="Lax",
            secure=request.is_secure,
            max_age=60 * 60 * 24 * 7,
        )
    return response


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


# ---------------------------------------------------------------------------
# Auth Endpoints
# ---------------------------------------------------------------------------


@app.route("/api/auth/signup", methods=["POST"])
def api_auth_signup():
    """Create a new Supabase Auth user account."""
    payload = request.get_json(silent=True) or {}
    email = str(payload.get("email") or "").strip()
    password = str(payload.get("password") or "")

    if not email or not password:
        return jsonify({"error": "Email and password are required."}), 400
    if len(password) < 6:
        return jsonify({"error": "Password must be at least 6 characters."}), 400

    try:
        result = auth_sign_up(email, password)
        resp = make_response(jsonify(result), 201)
        return _set_auth_cookie(resp, result.get("access_token"))
    except RuntimeError as exc:
        return jsonify({"error": str(exc)}), 503
    except Exception as exc:
        logger.warning("Signup failed for %s: %s", email, exc)
        return jsonify({"error": str(exc)}), 400


@app.route("/api/auth/login", methods=["POST"])
def api_auth_login():
    """Sign in via Supabase Auth and return access token + user email."""
    payload = request.get_json(silent=True) or {}
    email = str(payload.get("email") or "").strip()
    password = str(payload.get("password") or "")

    if not email or not password:
        return jsonify({"error": "Email and password are required."}), 400

    try:
        result = auth_sign_in(email, password)
        resp = make_response(jsonify(result), 200)
        return _set_auth_cookie(resp, result.get("access_token"))
    except RuntimeError as exc:
        return jsonify({"error": str(exc)}), 503
    except Exception as exc:
        logger.warning("Login failed for %s: %s", email, exc)
        return jsonify({"error": str(exc) or "Invalid login credentials."}), 401


@app.route("/api/auth/logout", methods=["POST"])
def api_auth_logout():
    """Clear auth cookie and notify Supabase Auth."""
    token = _extract_access_token()
    auth_sign_out(token)
    resp = make_response(jsonify({"ok": True, "message": "Signed out."}), 200)
    resp.delete_cookie(AUTH_COOKIE_NAME)
    return resp


@app.route("/api/auth/me", methods=["GET"])
def api_auth_me():
    """Verify the active access token and return the current user's profile."""
    user = _get_authenticated_user()
    if user is None:
        return jsonify({"authenticated": False, "error": "Not authenticated."}), 401
    return jsonify(
        {
            "authenticated": True,
            "user": {"id": user["id"], "email": user["email"]},
        }
    ), 200


# ---------------------------------------------------------------------------
# Discovery & AI Pitch Endpoints (usable before login)
# ---------------------------------------------------------------------------


@app.route("/api/search-leads", methods=["POST"])
def api_search_leads():
    """Discover local leads via Geoapify/Nominatim and score with Pandas (no login required)."""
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

        # If caller is authenticated, annotate any leads already saved in their CRM
        user = _get_authenticated_user()
        if user is not None and scored_leads:
            saved_rows = get_leads(user_id=user["id"], access_token=user["access_token"])
            saved_by_key = {
                (
                    str(r.get("name") or "").strip().lower(),
                    str(r.get("city") or "").strip().lower(),
                ): r
                for r in saved_rows
            }
            annotated = []
            for item in scored_leads:
                key = (
                    str(item.get("name") or "").strip().lower(),
                    str(item.get("city") or "").strip().lower(),
                )
                existing = saved_by_key.get(key)
                if existing:
                    annotated.append({**existing, **item, "id": existing["id"], "is_saved": True})
                else:
                    annotated.append({**item, "is_saved": False})
            scored_leads = annotated
        else:
            scored_leads = [{**item, "is_saved": False} for item in scored_leads]

        return jsonify(
            {
                "leads": scored_leads,
                "source": "fallback" if is_fallback else "live",
                "fallback_message": fallback_message,
                "count": len(scored_leads),
            }
        ), 200
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except Exception as exc:
        logger.exception("Unexpected error in /api/search-leads")
        return jsonify({"error": f"Failed to search leads: {exc}"}), 500


@app.route("/api/generate-pitch", methods=["POST"])
def api_generate_pitch():
    """Generate a tailored SansikS pitch & mini-audit, persisting to CRM when authenticated."""
    payload = request.get_json(silent=True) or {}
    lead_id = str(payload.get("lead_id") or "").strip()
    fallback_lead = payload.get("lead") if isinstance(payload.get("lead"), dict) else None
    user = _get_authenticated_user()

    lead = None
    if lead_id:
        if user is None and fallback_lead is None:
            return _auth_required_response()
        if user is not None:
            lead = get_lead_by_id(lead_id, user_id=user["id"], access_token=user["access_token"])

    if lead is None and fallback_lead is not None:
        lead = fallback_lead

    if lead is None:
        return jsonify({"error": "Lead not found."}), 404

    try:
        pitch_data = generate_pitch(lead)
        updated_lead = None
        if lead_id and user is not None:
            updated_lead = update_lead_pitch(
                lead_id,
                pitch_data,
                user_id=user["id"],
                access_token=user["access_token"],
            )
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


# ---------------------------------------------------------------------------
# Authenticated CRM Endpoints (RLS-scoped by user_id)
# ---------------------------------------------------------------------------


@app.route("/api/leads", methods=["GET"])
def api_get_leads():
    """Return the authenticated user's saved CRM leads, KPIs, and priority counts."""
    user = _get_authenticated_user()
    if user is None:
        return _auth_required_response()

    status_filter = request.args.get("status")
    priority_filter = request.args.get("priority")

    try:
        all_leads = get_leads(user_id=user["id"], access_token=user["access_token"])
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


@app.route("/api/leads", methods=["POST"])
def api_save_lead():
    """Save a discovered lead into the authenticated user's CRM."""
    user = _get_authenticated_user()
    if user is None:
        return _auth_required_response()

    payload = request.get_json(silent=True) or {}
    lead_data = payload.get("lead") if isinstance(payload.get("lead"), dict) else payload
    name = str(lead_data.get("name") or "").strip()
    if not name:
        return jsonify({"error": "Lead 'name' is required."}), 400

    try:
        saved = save_lead(lead_data, user_id=user["id"], access_token=user["access_token"])
        return jsonify({"lead": {**saved, "is_saved": True}}), 201
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except Exception as exc:
        logger.exception("Unexpected error saving lead")
        return jsonify({"error": f"Failed to save lead: {exc}"}), 500


@app.route("/api/leads/<lead_id>", methods=["PATCH"])
def api_update_lead(lead_id: str):
    """Update fields on an authenticated user's saved lead."""
    user = _get_authenticated_user()
    if user is None:
        return _auth_required_response()

    payload = request.get_json(silent=True) or {}
    try:
        updated = update_lead(
            lead_id,
            payload,
            user_id=user["id"],
            access_token=user["access_token"],
        )
        if updated is None:
            return jsonify({"error": "Lead not found."}), 404
        return jsonify({"lead": updated}), 200
    except ValueError as exc:
        return jsonify({"error": str(exc)}), 400
    except Exception as exc:
        logger.exception("Unexpected error updating lead")
        return jsonify({"error": f"Failed to update lead: {exc}"}), 500


@app.route("/api/leads/<lead_id>/status", methods=["PATCH"])
def api_update_lead_status(lead_id: str):
    """Validate and persist a CRM pipeline status transition for the authenticated user."""
    user = _get_authenticated_user()
    if user is None:
        return _auth_required_response()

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
        updated = update_lead_status(
            lead_id,
            new_status,
            user_id=user["id"],
            access_token=user["access_token"],
        )
        if updated is None:
            return jsonify({"error": "Lead not found."}), 404
        return jsonify({"lead": updated}), 200
    except Exception as exc:
        logger.exception("Unexpected error updating lead status")
        return jsonify({"error": f"Failed to update status: {exc}"}), 500


@app.route("/api/leads/<lead_id>", methods=["DELETE"])
def api_delete_lead(lead_id: str):
    """Delete a saved lead belonging to the authenticated user."""
    user = _get_authenticated_user()
    if user is None:
        return _auth_required_response()

    try:
        deleted = delete_lead(
            lead_id,
            user_id=user["id"],
            access_token=user["access_token"],
        )
        if not deleted:
            return jsonify({"error": "Lead not found."}), 404
        return jsonify({"deleted": True, "id": lead_id}), 200
    except Exception as exc:
        logger.exception("Unexpected error deleting lead")
        return jsonify({"error": f"Failed to delete lead: {exc}"}), 500


@app.route("/api/export-csv", methods=["GET"])
def api_export_csv():
    """Export the authenticated user's saved CRM leads to a downloadable CSV."""
    user = _get_authenticated_user()
    if user is None:
        return _auth_required_response()

    status_filter = request.args.get("status")
    priority_filter = request.args.get("priority")

    try:
        leads = get_leads(
            user_id=user["id"],
            status=status_filter,
            priority=priority_filter,
            access_token=user["access_token"],
        )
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
