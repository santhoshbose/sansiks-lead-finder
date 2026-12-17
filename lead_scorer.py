"""Deterministic Pandas lead scoring engine for SansikS."""

from __future__ import annotations

from typing import Any

import pandas as pd

HIGH_OPPORTUNITY_CATEGORIES: set[str] = {
    "cafes",
    "cafe",
    "restaurants",
    "restaurant",
    "clinics",
    "clinic",
    "salons",
    "salon",
    "gyms",
    "gym",
    "boutiques",
    "boutique",
    "real estate",
    "hotels",
    "hotel",
    "coaching centers",
    "coaching center",
}


def _has_text(series: pd.Series) -> pd.Series:
    """Return boolean Series where values are non-empty strings."""
    cleaned = series.fillna("").astype(str).str.strip()
    return (cleaned != "") & (~cleaned.str.lower().isin({"none", "null", "nan"}))


def _assign_priority(score: int) -> str:
    """Map numeric score (0-100) to CRM priority tier."""
    if score >= 75:
        return "Hot"
    if score >= 45:
        return "Warm"
    return "Low Priority"


def score_leads(leads: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Score normalized leads deterministically using Pandas and sort descending.

    Scoring rubric (max 100):
      +50: No website listed
      +25: Phone number available
      +15: High-opportunity category
      +10: Physical street address present
    """
    if not leads:
        return []

    df = pd.DataFrame(leads).copy()

    for col in ("name", "category", "city", "address", "phone", "website"):
        if col not in df.columns:
            df[col] = ""
        df[col] = df[col].fillna("").astype(str).str.strip()

    has_website = _has_text(df["website"])
    has_phone = _has_text(df["phone"])
    has_address = _has_text(df["address"])
    is_high_opp = df["category"].str.lower().str.strip().isin(HIGH_OPPORTUNITY_CATEGORIES)

    pts_no_website = (~has_website).astype(int) * 50
    pts_phone = has_phone.astype(int) * 25
    pts_category = is_high_opp.astype(int) * 15
    pts_address = has_address.astype(int) * 10

    df["score"] = (pts_no_website + pts_phone + pts_category + pts_address).clip(upper=100).astype(int)
    df["priority"] = df["score"].apply(_assign_priority)

    df["score_breakdown"] = [
        {
            "no_website": int(nw),
            "has_phone": int(ph),
            "high_opportunity_category": int(cat),
            "has_address": int(addr),
        }
        for nw, ph, cat, addr in zip(pts_no_website, pts_phone, pts_category, pts_address)
    ]

    df = df.sort_values(by=["score", "name"], ascending=[False, True], kind="mergesort").reset_index(drop=True)

    # Convert NaN values cleanly so downstream JSON serialization never produces invalid NaN tokens
    records = df.where(pd.notnull(df), None).to_dict(orient="records")
    return records
