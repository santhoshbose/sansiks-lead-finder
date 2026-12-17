"""Pytest suite for SansikS Lead Finder & Mini-CRM."""

from __future__ import annotations

import pytest

from app import app
from lead_scorer import score_leads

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
    """POST /api/search-leads returns valid JSON with scored leads for Tamil Nadu cities."""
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


def test_get_leads_returns_200_and_valid_list(client):
    """GET /api/leads returns HTTP 200, a list of leads, and computed CRM stats."""
    response = client.get("/api/leads")
    assert response.status_code == 200

    data = response.get_json()
    assert isinstance(data, dict)
    assert isinstance(data.get("leads"), list)
    assert isinstance(data.get("stats"), dict)
    assert isinstance(data.get("priority_distribution"), dict)

    for key in ("total", "hot", "pitches_ready", "contacted_or_won"):
        assert isinstance(data["stats"].get(key), int)

    for lead in data["leads"]:
        assert 0 <= int(lead["score"]) <= 100
        assert lead["priority"] in VALID_PRIORITIES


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
