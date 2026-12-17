"""AI outreach pitch & mini-audit generator powered by Google Gemini and Pydantic."""

from __future__ import annotations

import logging
import os
import re
from typing import Any, Literal
from urllib.parse import quote

from google import genai
from google.genai import types
from pydantic import BaseModel, Field, ValidationError, field_validator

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


class PitchSchema(BaseModel):
    """Strict structured output schema for SansikS outreach pitches."""

    recommended_package: Literal[
        "Business Website",
        "Portfolio Website",
        "E-Commerce Website",
        "Landing Page",
        "Web Application",
    ]
    suggested_offer: str = Field(..., description="Concise tailored value proposition for the business.")
    audit_points: list[str] = Field(..., description="Exactly 3 sharp digital-gap observations.")
    email_subject: str = Field(..., description="Compelling outreach email subject line.")
    email_body: str = Field(..., description="Professional outreach email signed by SansikS.")
    whatsapp_message: str = Field(..., description="Short, friendly WhatsApp outreach message.")

    @field_validator("suggested_offer", "email_subject", "email_body", "whatsapp_message")
    @classmethod
    def validate_non_empty_text(cls, value: str) -> str:
        cleaned = str(value or "").strip()
        if len(cleaned) < 5:
            raise ValueError("Text field must be a meaningful non-empty string.")
        return cleaned

    @field_validator("audit_points")
    @classmethod
    def validate_audit_points(cls, points: list[str]) -> list[str]:
        cleaned = [str(p).strip() for p in points if str(p).strip()]
        if len(cleaned) != 3:
            raise ValueError("audit_points must contain exactly 3 non-empty strings.")
        return cleaned

    @field_validator("email_body")
    @classmethod
    def ensure_agency_signature(cls, body: str) -> str:
        text = body.strip()
        if AGENCY_EMAIL.lower() not in text.lower():
            text = f"{text}\n\nBest regards,\n{AGENCY_NAME} Web Studio\n{AGENCY_EMAIL}"
        return text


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


def _fallback_pitch(lead: dict[str, Any]) -> dict[str, Any]:
    """Generate a polished niche-aware fallback pitch when Gemini is unavailable."""
    name = str(lead.get("name") or "your business").strip()
    category = str(lead.get("category") or "local business").strip()
    city = str(lead.get("city") or "your city").strip()
    website = str(lead.get("website") or "").strip()
    phone = str(lead.get("phone") or "").strip()
    address = str(lead.get("address") or "").strip()

    has_website = bool(website)
    package = _select_fallback_package(category, has_website)

    if not has_website:
        audit_points = [
            f"No dedicated website is linked for {name}, causing high-intent {city} searchers to land on third-party aggregators.",
            f"Mobile visitors looking up {category.lower()} services lack an instant menu/service showcase and direct booking CTA.",
            "Missing local SEO schema and fast WhatsApp/call conversion buttons reduces inbound inquiries from map searches.",
        ]
        offer = (
            f"Launch a high-converting, mobile-first {package} for {name} in 7 days "
            "with local Google SEO, service showcase, and instant WhatsApp inquiry capture."
        )
    else:
        audit_points = [
            f"{name}'s existing web presence ({website}) can be modernized with faster Core Web Vitals and sharper mobile UX.",
            f"Adding a dedicated conversion funnel tailored for {city} {category.lower()} customers can lift direct bookings.",
            "Integrating structured local schema and instant WhatsApp touchpoints reduces friction between discovery and action.",
        ]
        offer = (
            f"Upgrade {name} with a conversion-focused {package} designed to turn local "
            f"{city} traffic into booked calls and repeat customers."
        )

    contact_line = f" at {address}" if address else f" in {city}"
    phone_note = " and direct phone click-to-call" if phone else ""

    email_subject = f"Quick digital audit & website idea for {name} ({city})"
    email_body = (
        f"Hi {name} Team,\n\n"
        f"I came across {name}{contact_line} while researching top {category.lower()} businesses in {city}.\n\n"
        "We put together a quick 3-point digital observation for you:\n"
        f"1. {audit_points[0]}\n"
        f"2. {audit_points[1]}\n"
        f"3. {audit_points[2]}\n\n"
        f"At {AGENCY_NAME}, we specialize in crafting fast, modern {package}s{phone_note} "
        f"that help local brands convert map and search visitors into loyal clients.\n\n"
        f"Proposed Offer: {offer}\n\n"
        "Would you be open to a quick 10-minute walkthrough or seeing a free homepage concept?\n\n"
        f"Best regards,\n{AGENCY_NAME} Web Studio\n{AGENCY_EMAIL}"
    )

    whatsapp_message = (
        f"Hi {name} team! Found your {category.lower()} listing in {city}. "
        f"Noticed a quick growth opportunity around your online presence—at {AGENCY_NAME}, "
        f"we build conversion-focused {package}s for local businesses. "
        "Happy to share a free 3-point digital audit & sample layout if you're interested!"
    )

    validated = PitchSchema(
        recommended_package=package,  # type: ignore[arg-type]
        suggested_offer=offer,
        audit_points=audit_points,
        email_subject=email_subject,
        email_body=email_body,
        whatsapp_message=whatsapp_message,
    )
    return validated.model_dump()


def _build_prompt(lead: dict[str, Any]) -> str:
    """Build a focused prompt instructing Gemini to generate a SansikS agency pitch."""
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
        f"offering exactly these 5 core packages: {', '.join(SANSIKS_PACKAGES)}.\n"
        f"Agency contact email: {AGENCY_EMAIL}.\n\n"
        "Analyze this local business lead and produce a tailored mini-audit and outreach kit:\n"
        f"- Business Name: {name}\n"
        f"- Category: {category}\n"
        f"- City: {city}\n"
        f"- Address: {address}\n"
        f"- Phone: {phone}\n"
        f"- Website: {website}\n"
        f"- Lead Score: {score}/100 ({priority})\n\n"
        "Return ONLY valid JSON with these exact keys:\n"
        "{\n"
        '  "recommended_package": "<must be one of: Business Website | Portfolio Website | E-Commerce Website | Landing Page | Web Application>",\n'
        '  "suggested_offer": "<1-2 concise sentences tailored to their niche and digital gap>",\n'
        '  "audit_points": ["<point 1>", "<point 2>", "<point 3>"],\n'
        '  "email_subject": "<compelling, non-spammy subject line>",\n'
        f'  "email_body": "<concise professional outreach email from {AGENCY_NAME} signed with {AGENCY_EMAIL}>",\n'
        '  "whatsapp_message": "<short, friendly, high-converting WhatsApp outreach message under 400 chars>"\n'
        "}\n"
        "Rules: audit_points MUST contain exactly 3 specific, realistic observations."
    )


def generate_pitch(lead: dict[str, Any]) -> dict[str, Any]:
    """Generate a structured SansikS pitch & 3-point audit via Gemini with 1 repair retry."""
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
                response_schema=PitchSchema,
                temperature=0.4,
            ),
        )
        raw_text = _strip_json_fences(getattr(response, "text", "") or "")
        try:
            validated = PitchSchema.model_validate_json(raw_text)
            return validated.model_dump()
        except (ValidationError, ValueError) as first_err:
            logger.warning("Gemini output validation failed on first attempt (%s); running 1 repair retry.", first_err)
            repair_prompt = (
                "The previous JSON output failed schema validation.\n"
                f"Validation error: {first_err}\n"
                f"Previous output:\n{raw_text}\n\n"
                "Fix the JSON so it strictly conforms to the required schema:\n"
                f"- recommended_package: one of {', '.join(SANSIKS_PACKAGES)}\n"
                "- suggested_offer: string\n"
                "- audit_points: array of EXACTLY 3 concise strings\n"
                "- email_subject: string\n"
                f"- email_body: string signed by {AGENCY_NAME} with {AGENCY_EMAIL}\n"
                "- whatsapp_message: string\n"
                "Return ONLY valid JSON."
            )
            repair_resp = client.models.generate_content(
                model=GEMINI_MODEL,
                contents=repair_prompt,
                config=types.GenerateContentConfig(
                    response_mime_type="application/json",
                    response_schema=PitchSchema,
                    temperature=0.2,
                ),
            )
            repaired_text = _strip_json_fences(getattr(repair_resp, "text", "") or "")
            validated_repair = PitchSchema.model_validate_json(repaired_text)
            return validated_repair.model_dump()
    except Exception as exc:
        logger.warning("Gemini pitch generation failed (%s); using fallback template.", exc)
        return _fallback_pitch(lead)
