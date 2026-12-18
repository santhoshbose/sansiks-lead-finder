"""Pytest suite for SansikS Lead Finder & Mini-CRM."""

from __future__ import annotations

import json

import pytest

import storage
from app import app
from lead_scorer import score_leads
from pitch_generator import generate_pitch, parse_outreach_audit
from schemas import OutreachAudit

VALID_PRIORITIES = {"Hot", "Warm", "Low Priority"}


@pytest.fixture(scope="module")
def client():
    """Provide a Flask test client configured for testing."""
    app.config["TESTING"] = True
    with app.test_client() as test_client:
        yield test_client


def test_index_returns_200(client):
    """GET / returns HTTP 200 and renders the SansikS UI."""
    response = client.get("/")
    assert response.status_code == 200
    assert b"SansikS" in response.data


@pytest.mark.parametrize(
    ("city", "category"),
    [
        ("Coimbatore", "Cafes"),
        ("Salem", "Salons"),
        ("Chennai", "Clinics"),
        ("Ramanathapuram", "cinema"),
    ],
)
def test_search_leads_tamil_nadu_cities(client, city: str, category: str):
    """POST /api/search-leads works before login and returns valid scored leads."""
    response = client.post(
        "/api/search-leads",
        json={"city": city, "category": category},
    )
    assert response.status_code == 200

    data = response.get_json()
    assert isinstance(data, dict)
    assert isinstance(data.get("leads"), list)
    assert data.get("source") in {"live", "fallback"}
    assert data.get("count") == len(data["leads"])

    for lead in data["leads"]:
        assert isinstance(lead.get("name"), str) and lead["name"].strip()
        assert 0 <= int(lead["score"]) <= 100
        assert lead["priority"] in VALID_PRIORITIES
        assert isinstance(lead.get("score_breakdown"), dict)


def test_search_leads_validation_error(client):
    """POST /api/search-leads returns HTTP 400 when city or category is missing."""
    response = client.post("/api/search-leads", json={"city": "", "category": "Cafes"})
    assert response.status_code == 400
    data = response.get_json()
    assert "error" in data


def test_lead_scorer_ranges_priorities_and_sorting():
    """score_leads assigns 0–100 scores, valid priority tiers, breakdowns, and sorts descending."""
    sample_leads = [
        {
            "name": "Hot Cafe",
            "category": "Cafes",
            "city": "Coimbatore",
            "address": "12 Race Course Road",
            "phone": "+91 98422 11111",
            "website": "",
        },
        {
            "name": "Warm Boutique",
            "category": "Boutiques",
            "city": "Salem",
            "address": "",
            "phone": "",
            "website": "",
        },
        {
            "name": "Low Priority Hardware",
            "category": "Hardware",
            "city": "Chennai",
            "address": "55 Mount Road",
            "phone": "+91 98400 22222",
            "website": "https://hardware.example.in",
        },
        {
            "name": "Zero Score Entry",
            "category": "Other",
            "city": "Madurai",
            "address": "",
            "phone": "",
            "website": "https://other.example.in",
        },
    ]

    scored = score_leads(sample_leads)
    assert len(scored) == 4
    assert [lead["name"] for lead in scored] == [
        "Hot Cafe",
        "Warm Boutique",
        "Low Priority Hardware",
        "Zero Score Entry",
    ]

    by_name = {lead["name"]: lead for lead in scored}

    assert by_name["Hot Cafe"]["score"] == 100
    assert by_name["Hot Cafe"]["priority"] == "Hot"
    assert by_name["Hot Cafe"]["score_breakdown"] == {
        "no_website": 50,
        "has_phone": 25,
        "high_opportunity_category": 15,
        "has_address": 10,
    }

    assert by_name["Warm Boutique"]["score"] == 65
    assert by_name["Warm Boutique"]["priority"] == "Warm"

    assert by_name["Low Priority Hardware"]["score"] == 35
    assert by_name["Low Priority Hardware"]["priority"] == "Low Priority"

    assert by_name["Zero Score Entry"]["score"] == 0
    assert by_name["Zero Score Entry"]["priority"] == "Low Priority"

    for lead in scored:
        assert 0 <= lead["score"] <= 100
        assert lead["priority"] in VALID_PRIORITIES

    assert score_leads([]) == []


def test_outreach_audit_valid_json_and_code_fences():
    """OutreachAudit validates strict JSON and strips markdown code fences cleanly."""
    payload = {
        "subject_line": "Quick website upgrade idea for Kovai Roasters",
        "key_gap": "No dedicated website is linked for direct table or coffee orders.",
        "suggested_package": "Business Website",
        "pitch_body": "Hi Kovai Roasters team,\n\nWe can build a fast mobile site.\n\nSupportsansiks@gmail.com",
        "follow_up_note": "Hi! Happy to share a free homepage concept for Kovai Roasters.",
    }
    raw_json = json.dumps(payload)
    model = OutreachAudit.model_validate_json(raw_json)
    assert model.subject_line == payload["subject_line"]
    assert model.suggested_package == "Business Website"

    fenced = f"```json\n{raw_json}\n```"
    parsed = parse_outreach_audit(
        fenced,
        lead={"name": "Kovai Roasters", "category": "Cafes", "city": "Coimbatore"},
    )
    for key in ("subject_line", "key_gap", "suggested_package", "pitch_body", "follow_up_note"):
        assert parsed[key] == payload[key]


def test_outreach_audit_malformed_json_fallback(monkeypatch):
    """Malformed JSON or Gemini failure falls back to a valid OutreachAudit dict."""
    lead = {
        "name": "Salem Glow Salon",
        "category": "Salons",
        "city": "Salem",
        "address": "Five Roads, Salem",
        "phone": "+91 98422 55555",
        "website": "",
    }

    fallback = parse_outreach_audit("{not-valid-json", lead=lead)
    validated = OutreachAudit.model_validate(fallback)
    assert "Salem Glow Salon" in validated.subject_line
    assert validated.suggested_package

    monkeypatch.setenv("GEMINI_API_KEY", "")
    generated = generate_pitch(lead)
    validated_gen = OutreachAudit.model_validate(generated)
    assert validated_gen.follow_up_note
    assert "Supportsansiks@gmail.com" in validated_gen.pitch_body


def test_crm_routes_reject_unauthenticated_requests(client):
    """All CRM and auth-me routes reject unauthenticated callers with HTTP 401."""
    assert client.get("/api/auth/me").status_code == 401
    assert client.get("/api/leads").status_code == 401
    assert client.post("/api/leads", json={"name": "Unauth Cafe", "city": "Salem"}).status_code == 401
    assert client.patch("/api/leads/lead-1/status", json={"status": "Contacted"}).status_code == 401
    assert client.delete("/api/leads/lead-1").status_code == 401
    assert client.get("/api/export-csv").status_code == 401


def test_crm_routes_authenticated_and_scoped_by_user(client, monkeypatch, tmp_path):
    """Authenticated users can save, list, update, export, and delete only their own leads."""
    cache_file = tmp_path / "leads.json"
    monkeypatch.setattr(storage, "get_cache_path", lambda: str(cache_file))
    monkeypatch.setattr(storage, "_get_supabase_client", lambda access_token=None: None)

    fake_users = {
        "token-user-a": {"id": "user-a-uuid", "email": "alice@sansiks.dev", "access_token": "token-user-a"},
        "token-user-b": {"id": "user-b-uuid", "email": "bob@sansiks.dev", "access_token": "token-user-b"},
    }
    monkeypatch.setattr("app.verify_access_token", lambda tok: fake_users.get(tok))

    headers_a = {"Authorization": "Bearer token-user-a"}
    headers_b = {"Authorization": "Bearer token-user-b"}

    # Auth verification endpoint
    me_resp = client.get("/api/auth/me", headers=headers_a)
    assert me_resp.status_code == 200
    assert me_resp.get_json()["user"]["email"] == "alice@sansiks.dev"

    # User A saves a lead
    save_resp = client.post(
        "/api/leads",
        headers=headers_a,
        json={
            "lead": {
                "name": "Coimbatore Brew House",
                "category": "Cafes",
                "city": "Coimbatore",
                "address": "RS Puram",
                "phone": "+91 98422 00001",
                "website": "",
                "score": 100,
                "priority": "Hot",
                "score_breakdown": {"no_website": 50, "has_phone": 25, "high_opportunity_category": 15, "has_address": 10},
            }
        },
    )
    assert save_resp.status_code == 201
    saved_lead = save_resp.get_json()["lead"]
    lead_id = saved_lead["id"]
    assert saved_lead["user_id"] == "user-a-uuid"

    # User A lists their leads
    list_a = client.get("/api/leads", headers=headers_a)
    assert list_a.status_code == 200
    data_a = list_a.get_json()
    assert len(data_a["leads"]) == 1
    assert data_a["leads"][0]["name"] == "Coimbatore Brew House"
    assert data_a["stats"]["total"] == 1

    # User B sees zero leads (RLS / user_id isolation)
    list_b = client.get("/api/leads", headers=headers_b)
    assert list_b.status_code == 200
    assert list_b.get_json()["leads"] == []

    # User B cannot update or delete User A's lead
    assert (
        client.patch(
            f"/api/leads/{lead_id}/status",
            headers=headers_b,
            json={"status": "Won"},
        ).status_code
        == 404
    )
    assert client.delete(f"/api/leads/{lead_id}", headers=headers_b).status_code == 404

    # User A updates status and exports CSV
    patch_resp = client.patch(
        f"/api/leads/{lead_id}/status",
        headers=headers_a,
        json={"status": "Contacted"},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.get_json()["lead"]["status"] == "Contacted"

    csv_resp = client.get("/api/export-csv", headers=headers_a)
    assert csv_resp.status_code == 200
    assert b"Coimbatore Brew House" in csv_resp.data

    # User A deletes their lead
    del_resp = client.delete(f"/api/leads/{lead_id}", headers=headers_a)
    assert del_resp.status_code == 200
    assert client.get("/api/leads", headers=headers_a).get_json()["leads"] == []
