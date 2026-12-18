"""Pydantic schemas for AI-generated SansikS outreach audits."""

from __future__ import annotations

from pydantic import BaseModel, Field, field_validator


class OutreachAudit(BaseModel):
    """Structured outreach pitch and gap audit generated for a local business lead."""

    subject_line: str = Field(..., description="Compelling cold outreach email subject line.")
    key_gap: str = Field(..., description="Primary digital presence gap observed for the business.")
    suggested_package: str = Field(
        ...,
        description=(
            "Recommended SansikS package (Business Website, Portfolio Website, "
            "E-Commerce Website, Landing Page, or Web Application)."
        ),
    )
    pitch_body: str = Field(..., description="Concise outreach email body from SansikS.")
    follow_up_note: str = Field(..., description="Short WhatsApp or follow-up outreach note.")

    @field_validator(
        "subject_line",
        "key_gap",
        "suggested_package",
        "pitch_body",
        "follow_up_note",
    )
    @classmethod
    def validate_non_empty(cls, value: str) -> str:
        cleaned = str(value or "").strip()
        if not cleaned:
            raise ValueError("Field must be a non-empty string.")
        return cleaned
