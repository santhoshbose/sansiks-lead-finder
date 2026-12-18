"""AI outreach pitch & mini-audit generator powered by Google Gemini and Pydantic."""

from __future__ import annotations

import logging
import os
import re
from typing import Any
from urllib.parse import quote

from google import genai
from google.genai import types
from pydantic import ValidationError

from schemas import OutreachAudit

logger = logging.getLogger(__name__)

GEMINI_MODEL = "gemini-3.5-flash-lite"
AGENCY_NAME = "SansikS"
AGENCY_EMAIL = "Supportsansiks@gmail.com"

SANSIKS_PACKAGES = (
    "Business Website",
    "Portfolio Website",
    "E-Commerce Website",
    "Landing Page",
    "Web Application",
)


def normalize_indian_phone(phone: str) -> str:
    """Strip non-digits and prepend '91' to 10-digit Indian phone numbers for wa.me links."""
    digits = re.sub(r"\D", "", str(phone or ""))
    if not digits:
        return ""
    if len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    if len(digits) == 10:
        return f"91{digits}"
    return digits


def build_whatsapp_url(phone: str, message: str) -> str:
    """Construct a valid wa.me deep link with URL-encoded outreach message."""
    normalized = normalize_indian_phone(phone)
    encoded_msg = quote(message or "", safe="")
    if normalized:
        return f"https://wa.me/{normalized}?text={encoded_msg}"
    return f"https://wa.me/?text={encoded_msg}"


def build_mailto_url(subject: str, body: str, to_email: str = "") -> str:
    """Construct a pre-filled mailto: URL for instant email drafting."""
    recipient = quote(to_email.strip(), safe="@.") if to_email else ""
    encoded_subject = quote(subject or "", safe="")
    encoded_body = quote(body or "", safe="")
    return f"mailto:{recipient}?subject={encoded_subject}&body={encoded_body}"


def _strip_json_fences(raw_text: str) -> str:
    """Remove optional markdown code fences around JSON responses."""
    text = (raw_text or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text, flags=re.IGNORECASE)
        text = re.sub(r"\s*```$", "", text)
    return text.strip()


def _select_fallback_package(category: str, has_website: bool) -> str:
    """Choose the best-fitting SansikS package deterministically for fallback templates."""
    cat = (category or "").lower()
    if any(k in cat for k in ("boutique", "jewelry", "jewellery", "shop", "bakery", "store")):
        return "E-Commerce Website"
    if any(k in cat for k in ("salon", "real estate", "architect", "studio", "photography")):
        return "Portfolio Website" if not has_website else "Landing Page"
    if any(k in cat for k in ("coaching", "clinic", "gym")):
        return "Web Application" if has_website else "Business Website"
    if has_website:
        return "Landing Page"
    return "Business Website"


def _ensure_signature(body: str) -> str:
    text = (body or "").strip()
    if AGENCY_EMAIL.lower() not in text.lower():
        text = f"{text}\n\nBest regards,\n{AGENCY_NAME} Web Studio\n{AGENCY_EMAIL}"
    return text


def _enrich_pitch_payload(audit: OutreachAudit, lead: dict[str, Any]) -> dict[str, Any]:
    """Return validated OutreachAudit keys plus CRM/modal compatibility fields."""
    pitch_body = _ensure_signature(audit.pitch_body)
    website = str(lead.get("website") or "").strip()
    city = str(lead.get("city") or "your city").strip()
    category = str(lead.get("category") or "local business").strip()

    supporting_gap = (
        f"Current online visibility in {city} relies on directory listings instead of a conversion-focused {audit.suggested_package}."
        if not website
        else f"Existing site ({website}) can convert more {city} {category.lower()} traffic with sharper mobile speed and local SEO."
    )

    return {
        "subject_line": audit.subject_line,
        "key_gap": audit.key_gap,
        "suggested_package": audit.suggested_package,
        "pitch_body": pitch_body,
        "follow_up_note": audit.follow_up_note,
        "recommended_package": audit.suggested_package,
        "suggested_offer": f"{audit.suggested_package} — {audit.key_gap}",
        "audit_points": [
            audit.key_gap,
            supporting_gap,
            f"Recommended action: {audit.follow_up_note}",
        ],
        "email_subject": audit.subject_line,
        "email_body": pitch_body,
        "whatsapp_message": audit.follow_up_note,
    }


def _fallback_audit(lead: dict[str, Any]) -> OutreachAudit:
    """Generate a deterministic niche-aware OutreachAudit fallback."""
    name = str(lead.get("name") or "your business").strip()
    category = str(lead.get("category") or "local business").strip()
    city = str(lead.get("city") or "your city").strip()
    website = str(lead.get("website") or "").strip()
    address = str(lead.get("address") or "").strip()

    has_website = bool(website)
    package = _select_fallback_package(category, has_website)

    if not has_website:
        key_gap = (
            f"{name} has no dedicated website listed, so high-intent {city} customers "
            "cannot preview services or book directly from search."
        )
    else:
        key_gap = (
            f"{name}'s existing site ({website}) lacks a tailored local {category.lower()} "
            f"conversion funnel and instant WhatsApp lead capture for {city} visitors."
        )

    contact_line = f" at {address}" if address else f" in {city}"
    subject_line = f"Quick digital audit & {package} idea for {name} ({city})"
    pitch_body = (
        f"Hi {name} Team,\n\n"
        f"I came across {name}{contact_line} while researching top {category.lower()} businesses in {city}.\n\n"
        f"Key observation: {key_gap}\n\n"
        f"At {AGENCY_NAME}, we build fast, mobile-first {package}s tailored to turn local "
        "search and map traffic into direct inquiries and bookings.\n\n"
        "Would you be open to a quick 10-minute walkthrough or seeing a free homepage concept?\n\n"
        f"Best regards,\n{AGENCY_NAME} Web Studio\n{AGENCY_EMAIL}"
    )
    follow_up_note = (
        f"Hi {name} team! Found your {category.lower()} listing in {city}. "
        f"At {AGENCY_NAME}, we noticed a quick growth gap and can share a free {package} concept & mini-audit!"
    )

    return OutreachAudit(
        subject_line=subject_line,
        key_gap=key_gap,
        suggested_package=package,
        pitch_body=pitch_body,
        follow_up_note=follow_up_note,
    )


def _fallback_pitch(lead: dict[str, Any]) -> dict[str, Any]:
    """Return enriched fallback pitch dict matching OutreachAudit + CRM fields."""
    return _enrich_pitch_payload(_fallback_audit(lead), lead)


def parse_outreach_audit(raw_text: str, lead: dict[str, Any] | None = None) -> dict[str, Any]:
    """Validate raw JSON text against OutreachAudit, falling back cleanly if malformed."""
    cleaned = _strip_json_fences(raw_text)
    lead_data = lead or {}
    try:
        validated = OutreachAudit.model_validate_json(cleaned)
        return _enrich_pitch_payload(validated, lead_data)
    except (ValidationError, ValueError) as exc:
        logger.warning("OutreachAudit validation failed (%s); returning fallback dict.", exc)
        return _fallback_pitch(lead_data)


def _build_prompt(lead: dict[str, Any]) -> str:
    """Build a focused prompt instructing Gemini to return JSON matching OutreachAudit."""
    name = lead.get("name") or "Unknown Business"
    category = lead.get("category") or "Local Business"
    city = lead.get("city") or "Unknown City"
    address = lead.get("address") or "Not listed"
    phone = lead.get("phone") or "Not listed"
    website = lead.get("website") or "None (No website listed)"
    score = lead.get("score", "N/A")
    priority = lead.get("priority", "N/A")

    return (
        f"You are a senior growth strategist at {AGENCY_NAME}, a modern web development agency "
        f"offering these core packages: {', '.join(SANSIKS_PACKAGES)}.\n"
        f"Agency contact email: {AGENCY_EMAIL}.\n\n"
        "Analyze this local business lead and return ONLY valid JSON matching the OutreachAudit schema:\n"
        f"- Business Name: {name}\n"
        f"- Category: {category}\n"
        f"- City: {city}\n"
        f"- Address: {address}\n"
        f"- Phone: {phone}\n"
        f"- Website: {website}\n"
        f"- Lead Score: {score}/100 ({priority})\n\n"
        "Required JSON keys:\n"
        "{\n"
        '  "subject_line": "<compelling, concise cold email subject line>",\n'
        '  "key_gap": "<1 specific digital-presence gap observed for this business>",\n'
        f'  "suggested_package": "<one of: {" | ".join(SANSIKS_PACKAGES)}>",\n'
        f'  "pitch_body": "<concise professional email body from {AGENCY_NAME} signed with {AGENCY_EMAIL}>",\n'
        '  "follow_up_note": "<short friendly WhatsApp / follow-up outreach note under 350 chars>"\n'
        "}"
    )


def generate_pitch(lead: dict[str, Any]) -> dict[str, Any]:
    """Generate a structured SansikS pitch & gap audit via Gemini validated by OutreachAudit."""
    api_key = (os.getenv("GEMINI_API_KEY") or "").strip()
    if not api_key:
        logger.warning("GEMINI_API_KEY missing; using deterministic fallback pitch template.")
        return _fallback_pitch(lead)

    try:
        client = genai.Client(api_key=api_key)
        prompt = _build_prompt(lead)

        response = client.models.generate_content(
            model=GEMINI_MODEL,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_mime_type="application/json",
                response_schema=OutreachAudit,
                temperature=0.4,
            ),
        )
        raw_text = _strip_json_fences(getattr(response, "text", "") or "")
        try:
            validated = OutreachAudit.model_validate_json(raw_text)
            return _enrich_pitch_payload(validated, lead)
        except (ValidationError, ValueError) as first_err:
            logger.warning(
                "Gemini output failed OutreachAudit validation on first attempt (%s); running 1 repair retry.",
                first_err,
            )
            repair_prompt = (
                "The previous JSON output failed OutreachAudit validation.\n"
                f"Validation error: {first_err}\n"
                f"Previous output:\n{raw_text}\n\n"
                "Return ONLY valid JSON with non-empty string values for these exact keys:\n"
                "- subject_line\n"
                "- key_gap\n"
                f"- suggested_package (one of {', '.join(SANSIKS_PACKAGES)})\n"
                f"- pitch_body (signed with {AGENCY_EMAIL})\n"
                "- follow_up_note"
            )
            repair_resp = client.models.generate_content(
                model=GEMINI_MODEL,
                contents=repair_prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=OutreachAudit,
                    temperature=0.2,
                ),
            )
            repaired_text = _strip_json_fences(getattr(repair_resp, "text", "") or "")
            return parse_outreach_audit(repaired_text, lead)
    except Exception as exc:
        logger.warning("Gemini pitch generation failed (%s); using fallback template.", exc)
        return _fallback_pitch(lead)
