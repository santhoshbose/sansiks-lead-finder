"""Geoapify Places API primary lead discovery with Nominatim & /tmp/leads.json fallback."""

from __future__ import annotations

import json
import logging
import os
import re
import tempfile
import threading
import time
from typing import Any

import requests

logger = logging.getLogger(__name__)

GEOAPIFY_GEOCODE_URL = "https://api.geoapify.com/v1/geocode/search"
GEOAPIFY_PLACES_URL = "https://api.geoapify.com/v2/places"
GEOAPIFY_TIMEOUT_SECONDS = 20
GEOAPIFY_RADIUS_METERS = 10000
GEOAPIFY_EXPANDED_RADIUS_METERS = 25000

NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
NOMINATIM_TIMEOUT_SECONDS = 15
USER_AGENT = "SansikS-LeadFinder/1.0"

_fetch_state = threading.local()

# Map UI/agency categories to Geoapify Places category identifiers.
GEOAPIFY_CATEGORY_MAP: dict[str, str] = {
    "cafes": "catering.cafe",
    "cafe": "catering.cafe",
    "restaurants": "catering.restaurant",
    "restaurant": "catering.restaurant",
    "clinics": "healthcare.clinic_or_praxis",
    "clinic": "healthcare.clinic_or_praxis",
    "salons": "service.beauty",
    "salon": "service.beauty",
    "gyms": "sport.fitness",
    "gym": "sport.fitness",
    "boutiques": "commercial.clothing",
    "boutique": "commercial.clothing",
    "real estate": "office.estate_agent",
    "coaching centers": "education.school",
    "coaching center": "education.school",
    "hotels": "accommodation.hotel",
    "hotel": "accommodation.hotel",
}

# Keyword substring rules for custom categories before falling back to commercial + name filter.
GEOAPIFY_KEYWORD_RULES: tuple[tuple[tuple[str, ...], str], ...] = (
    (("theatre", "theater", "cinema", "movie", "multiplex"), "entertainment.cinema,entertainment.culture.theatre"),
    (("bakery", "sweet", "cake"), "commercial.food_and_drink.bakery"),
    (("hotel", "lodge", "resort"), "accommodation.hotel"),
    (("school", "college", "academy", "coaching", "tuition"), "education"),
    (("pharmacy", "medical", "chemist"), "healthcare.pharmacy"),
    (("hospital",), "healthcare.hospital"),
    (("supermarket", "grocery"), "commercial.supermarket"),
    (("textile", "silk", "clothing", "dress", "boutique"), "commercial.clothing"),
    (("jewel", "gold"), "commercial.jewelry"),
    (("electronic", "mobile", "computer"), "commercial.elektronics"),
    (("salon", "parlour", "parlor", "spa", "beauty"), "service.beauty"),
    (("gym", "fitness"), "sport.fitness"),
    (("cafe", "coffee"), "catering.cafe"),
    (("restaurant", "biryani", "tiffin", "mess"), "catering.restaurant"),
)


def _set_last_fetch_meta(source: str, fallback_message: str | None = None) -> None:
    _fetch_state.meta = {
        "source": source,
        "fallback_message": fallback_message,
    }


def get_last_fetch_meta() -> dict[str, Any]:
    """Return metadata from the most recent fetch_leads() call on the current thread."""
    meta = getattr(_fetch_state, "meta", None)
    if isinstance(meta, dict):
        return dict(meta)
    return {"source": "live", "fallback_message": None}


def get_cache_path() -> str:
    """Return /tmp/leads.json for Vercel compatibility, with Windows fallback if needed."""
    primary = "/tmp/leads.json"
    try:
        os.makedirs("/tmp", exist_ok=True)
        return primary
    except OSError:
        return os.path.join(tempfile.gettempdir(), "leads.json")


def _first_non_empty(mapping: dict[str, Any], keys: tuple[str, ...]) -> str:
    """Return the first non-empty stripped string value from a mapping."""
    for key in keys:
        val = str(mapping.get(key, "") or "").strip()
        if val:
            return val
    return ""


def _resolve_geoapify_category(category: str) -> tuple[str, str | None]:
    """Map user category label to (geoapify_categories, optional_name_filter)."""
    raw_clean = (category or "").strip()
    normalized = re.sub(r"\s+", " ", raw_clean.lower())
    if normalized in GEOAPIFY_CATEGORY_MAP:
        return GEOAPIFY_CATEGORY_MAP[normalized], None
    if normalized.endswith("s") and normalized[:-1] in GEOAPIFY_CATEGORY_MAP:
        return GEOAPIFY_CATEGORY_MAP[normalized[:-1]], None

    for keywords, geoapify_cat in GEOAPIFY_KEYWORD_RULES:
        if any(kw in normalized for kw in keywords):
            return geoapify_cat, None

    return "commercial", (raw_clean or None)


def _geocode_city_geoapify(city: str, api_key: str) -> tuple[float, float]:
    """Step A: Geocode target city to (lat, lon) via Geoapify Geocoding API."""
    clean_city = city.strip()
    paren_match = re.search(r"\(([^)]+)\)", clean_city)
    if "," not in clean_city:
        attempts = [{"text": f"{clean_city}, India", "type": "city"}]
        if paren_match:
            attempts.append({"text": f"{paren_match.group(1).strip()}, India", "type": "city"})
        attempts.append({"text": clean_city})
    else:
        attempts = [{"text": clean_city}]

    for extra_params in attempts:
        params = {
            **extra_params,
            "format": "json",
            "apiKey": api_key,
        }
        response = requests.get(
            GEOAPIFY_GEOCODE_URL,
            params=params,
            timeout=GEOAPIFY_TIMEOUT_SECONDS,
        )
        print(
            f"[Geoapify] Geocode '{extra_params['text']}' -> HTTP {response.status_code}",
            flush=True,
        )
        if response.status_code >= 400:
            print(f"[Geoapify] Geocode error body: {response.text[:300]}", flush=True)
        response.raise_for_status()

        payload = response.json()
        results = payload.get("results")
        if isinstance(results, list) and results:
            lat = float(results[0]["lat"])
            lon = float(results[0]["lon"])
            print(
                f"[Geoapify] Geocoded '{clean_city}' -> lat={lat}, lon={lon}",
                flush=True,
            )
            return lat, lon

    raise ValueError(f"Geoapify could not geocode city '{clean_city}'")


def _extract_geoapify_phone(props: dict[str, Any]) -> str:
    """Extract phone from Geoapify contact or datasource.raw properties."""
    contact = props.get("contact") if isinstance(props.get("contact"), dict) else {}
    phone = _first_non_empty(contact, ("phone", "mobile"))
    if phone:
        return phone

    datasource = props.get("datasource") if isinstance(props.get("datasource"), dict) else {}
    raw = datasource.get("raw") if isinstance(datasource.get("raw"), dict) else {}
    return _first_non_empty(raw, ("phone", "contact:phone", "mobile", "contact:mobile"))


def _extract_geoapify_website(props: dict[str, Any]) -> str:
    """Extract website from Geoapify properties, contact, or datasource.raw."""
    website = _first_non_empty(props, ("website", "url"))
    if website:
        return website

    contact = props.get("contact") if isinstance(props.get("contact"), dict) else {}
    website = _first_non_empty(contact, ("website", "url"))
    if website:
        return website

    datasource = props.get("datasource") if isinstance(props.get("datasource"), dict) else {}
    raw = datasource.get("raw") if isinstance(datasource.get("raw"), dict) else {}
    return _first_non_empty(raw, ("website", "contact:website", "url", "contact:url"))


def _normalize_geoapify_features(
    features: list[dict[str, Any]], city: str, category: str
) -> list[dict[str, Any]]:
    """Filter unnamed Geoapify places, normalize fields, and deduplicate by lowercase name."""
    seen_names: set[str] = set()
    normalized: list[dict[str, Any]] = []
    clean_city = city.strip()
    clean_category = category.strip()

    for feature in features:
        if not isinstance(feature, dict):
            continue
        props = feature.get("properties")
        if not isinstance(props, dict):
            continue

        name = str(props.get("name") or "").strip()
        if not name:
            continue

        name_key = name.lower()
        if name_key in seen_names:
            continue
        seen_names.add(name_key)

        address = _first_non_empty(props, ("formatted", "address_line2", "address_line1"))
        phone = _extract_geoapify_phone(props)
        website = _extract_geoapify_website(props)

        normalized.append(
            {
                "name": name,
                "category": clean_category,
                "city": clean_city,
                "address": address,
                "phone": phone,
                "website": website,
            }
        )

    return normalized


def _redact_api_key(url: str) -> str:
    """Mask apiKey query parameter in console debug logs."""
    return re.sub(r"(apiKey=)[^&]+", r"\1***", url or "")


def _query_geoapify_places(
    lat: float,
    lon: float,
    geoapify_cat: str,
    name_filter: str | None,
    radius_meters: int,
    api_key: str,
    city: str,
    category: str,
) -> list[dict[str, Any]]:
    """Execute a single Geoapify Places API request and log URL, HTTP status, and counts."""
    params: dict[str, Any] = {
        "categories": geoapify_cat,
        "filter": f"circle:{lon},{lat},{radius_meters}",
        "limit": 20,
        "apiKey": api_key,
    }
    if name_filter:
        params["name"] = name_filter

    response = requests.get(
        GEOAPIFY_PLACES_URL,
        params=params,
        timeout=GEOAPIFY_TIMEOUT_SECONDS,
    )
    print(
        f"[Geoapify] GET {_redact_api_key(response.url)} -> HTTP {response.status_code}",
        flush=True,
    )
    if response.status_code >= 400:
        print(f"[Geoapify] Places error body: {response.text[:300]}", flush=True)
    response.raise_for_status()

    payload = response.json()
    features = payload.get("features")
    if not isinstance(features, list):
        raise ValueError("Malformed Geoapify Places response: missing features array")

    leads = _normalize_geoapify_features(features, city, category)
    print(
        f"[Geoapify] Count for '{city}' / '{category}' (radius={radius_meters}m): "
        f"raw_features={len(features)}, normalized_leads={len(leads)}",
        flush=True,
    )
    return leads


def _fetch_leads_via_geoapify(city: str, category: str, api_key: str) -> list[dict[str, Any]]:
    """Step A + Step B: Geocode city and fetch local places via Geoapify Places API."""
    lat, lon = _geocode_city_geoapify(city, api_key)
    geoapify_cat, name_filter = _resolve_geoapify_category(category)

    leads = _query_geoapify_places(
        lat, lon, geoapify_cat, name_filter, GEOAPIFY_RADIUS_METERS, api_key, city, category
    )
    if not leads and geoapify_cat == "entertainment.cinema,entertainment.culture.theatre":
        print(
            f"[Geoapify] 0 results for {geoapify_cat} at {GEOAPIFY_RADIUS_METERS}m; "
            f"retrying with {GEOAPIFY_EXPANDED_RADIUS_METERS}m radius...",
            flush=True,
        )
        leads = _query_geoapify_places(
            lat,
            lon,
            geoapify_cat,
            name_filter,
            GEOAPIFY_EXPANDED_RADIUS_METERS,
            api_key,
            city,
            category,
        )

    return leads


def _format_nominatim_address(item: dict[str, Any]) -> str:
    """Build a clean street/locality address from Nominatim addressdetails."""
    addr = item.get("address")
    if isinstance(addr, dict):
        parts: list[str] = []
        street_parts = [
            str(addr.get("house_number", "")).strip(),
            str(addr.get("road") or addr.get("pedestrian") or "").strip(),
        ]
        street_line = " ".join(p for p in street_parts if p)
        if street_line:
            parts.append(street_line)

        locality = _first_non_empty(addr, ("neighbourhood", "suburb", "city_district"))
        if locality and locality not in parts:
            parts.append(locality)

        city_part = _first_non_empty(addr, ("city", "town", "village", "state_district"))
        if city_part and city_part not in parts:
            parts.append(city_part)

        if parts:
            return ", ".join(parts)

    return str(item.get("display_name") or "").strip()


def _normalize_nominatim_results(
    results: list[dict[str, Any]], city: str, category: str
) -> list[dict[str, Any]]:
    """Map Nominatim POI results into the normalized SansikS lead dictionary format."""
    seen_names: set[str] = set()
    normalized: list[dict[str, Any]] = []
    clean_city = city.strip()
    clean_category = category.strip()

    for item in results:
        if not isinstance(item, dict):
            continue

        name = str(item.get("name") or "").strip()
        if not name:
            display = str(item.get("display_name") or "").strip()
            name = display.split(",")[0].strip() if display else ""

        if not name or name.lower() == clean_city.lower():
            continue

        name_key = name.lower()
        if name_key in seen_names:
            continue
        seen_names.add(name_key)

        extratags = item.get("extratags")
        if not isinstance(extratags, dict):
            extratags = {}

        phone = _first_non_empty(extratags, ("phone", "contact:phone", "mobile", "contact:mobile"))
        website = _first_non_empty(extratags, ("website", "contact:website", "url", "contact:url"))
        address = _format_nominatim_address(item)

        normalized.append(
            {
                "name": name,
                "category": clean_category,
                "city": clean_city,
                "address": address,
                "phone": phone,
                "website": website,
            }
        )

    return normalized


def _singularize_category(category: str) -> str:
    clean = category.strip()
    lower = clean.lower()
    if lower in {"real estate", "jewelry", "jewellery"}:
        return clean
    if lower.endswith("ies") and len(clean) > 3:
        return f"{clean[:-3]}y"
    if lower.endswith("s") and not lower.endswith("ss") and len(clean) > 2:
        return clean[:-1]
    return clean


def _search_leads_via_nominatim(city: str, category: str) -> list[dict[str, Any]]:
    """Fallback direct Nominatim POI search when Geoapify is missing or fails."""
    clean_city = city.strip()
    clean_category = category.strip()
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "application/json",
    }

    singular = _singularize_category(clean_category)
    search_terms = [clean_category]
    if singular.lower() != clean_category.lower():
        search_terms.append(singular)
    if ("theatre" in clean_category.lower() or "theater" in clean_category.lower()) and "cinema" not in {
        t.lower() for t in search_terms
    }:
        search_terms.append("cinema")

    for idx, term in enumerate(search_terms):
        if idx > 0:
            time.sleep(1.0)
        q_val = f"{term} {clean_city}"
        params = {
            "q": q_val,
            "format": "json",
            "addressdetails": 1,
            "extratags": 1,
            "limit": 15,
        }
        response = requests.get(
            NOMINATIM_URL,
            params=params,
            headers=headers,
            timeout=NOMINATIM_TIMEOUT_SECONDS,
        )
        print(
            f"[Nominatim] GET q='{q_val}' -> HTTP {response.status_code}",
            flush=True,
        )
        if response.status_code >= 400:
            print(f"[Nominatim] Error body: {response.text[:300]}", flush=True)
        response.raise_for_status()

        payload = response.json()
        if not isinstance(payload, list):
            raise ValueError("Malformed Nominatim search response: expected JSON list")

        leads = _normalize_nominatim_results(payload, clean_city, clean_category)
        if leads:
            print(
                f"[Nominatim] Returned {len(leads)} normalized leads for '{q_val}'.",
                flush=True,
            )
            return leads

    print(
        f"[Nominatim] Returned 0 leads for '{clean_city}' / '{clean_category}'.",
        flush=True,
    )
    return []


def _read_cache() -> list[dict[str, Any]]:
    """Read cached lead list from /tmp/leads.json safely."""
    cache_path = get_cache_path()
    if not os.path.exists(cache_path):
        return []
    try:
        with open(cache_path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if isinstance(data, list):
            return [item for item in data if isinstance(item, dict)]
        if isinstance(data, dict) and isinstance(data.get("leads"), list):
            return [item for item in data["leads"] if isinstance(item, dict)]
    except (OSError, ValueError, TypeError) as exc:
        logger.warning("Failed reading lead cache %s: %s", cache_path, exc)
    return []


def _write_cache(leads: list[dict[str, Any]]) -> None:
    """Merge newly fetched live leads into /tmp/leads.json without clobbering CRM fields."""
    if not leads:
        return
    cache_path = get_cache_path()
    existing = _read_cache()
    merged: dict[tuple[str, str], dict[str, Any]] = {}

    for item in existing:
        key = (
            str(item.get("name", "")).strip().lower(),
            str(item.get("city", "")).strip().lower(),
        )
        if key[0]:
            merged[key] = item

    for item in leads:
        key = (
            str(item.get("name", "")).strip().lower(),
            str(item.get("city", "")).strip().lower(),
        )
        if not key[0]:
            continue
        if key in merged:
            merged[key] = {**merged[key], **item}
        else:
            merged[key] = item

    try:
        with open(cache_path, "w", encoding="utf-8") as fh:
            json.dump(list(merged.values()), fh, indent=2, ensure_ascii=False)
    except OSError as exc:
        logger.warning("Failed writing lead cache %s: %s", cache_path, exc)


def _categories_match(cached_category: str, requested_category: str) -> bool:
    """Compare category labels case-insensitively, handling singular/plural forms."""
    a = cached_category.strip().lower()
    b = requested_category.strip().lower()
    if not a or not b:
        return False
    return a == b or _singularize_category(a).lower() == _singularize_category(b).lower()


def _load_fallback_leads(city: str, category: str, reason: str) -> list[dict[str, Any]]:
    """Return cached leads from /tmp/leads.json matching the requested city and category."""
    cached = _read_cache()
    clean_city = city.strip()
    clean_category = category.strip()
    city_l = clean_city.lower()

    matched = [
        item
        for item in cached
        if str(item.get("city", "")).strip().lower() == city_l
        and _categories_match(str(item.get("category", "")), clean_category)
    ]

    if not matched:
        msg = (
            f"Live lookup failed ({reason}) and no cached leads exist in "
            f"/tmp/leads.json for '{clean_city}' ({clean_category})."
        )
        print(f"[Fallback] {msg}", flush=True)
        _set_last_fetch_meta("fallback", msg)
        return []

    fallback_msg = (
        f"Live lookup failed ({reason}). "
        f"Showing {len(matched)} cached lead(s) for '{clean_city}' ({clean_category}) from /tmp/leads.json."
    )
    print(f"[Fallback] {fallback_msg}", flush=True)
    _set_last_fetch_meta("fallback", fallback_msg)

    tagged: list[dict[str, Any]] = []
    for item in matched:
        tagged.append(
            {
                "name": str(item.get("name", "")).strip(),
                "category": str(item.get("category") or clean_category).strip(),
                "city": str(item.get("city", "")).strip(),
                "address": str(item.get("address", "") or "").strip(),
                "phone": str(item.get("phone", "") or "").strip(),
                "website": str(item.get("website", "") or "").strip(),
                "is_fallback": True,
                "fallback_message": fallback_msg,
            }
        )
    return tagged


def fetch_leads(city: str, category: str) -> list[dict[str, Any]]:
    """Discover local business leads via Geoapify Places API, falling back to Nominatim and /tmp/leads.json."""
    clean_city = (city or "").strip()
    clean_category = (category or "").strip()
    if not clean_city or not clean_category:
        raise ValueError("Both city and category are required.")

    _set_last_fetch_meta("live", None)
    geoapify_key = (os.getenv("GEOAPIFY_API_KEY") or "").strip()
    geoapify_reason = ""

    # 1. Primary source: Geoapify Places API
    if geoapify_key:
        try:
            leads = _fetch_leads_via_geoapify(clean_city, clean_category, geoapify_key)
            if leads:
                _write_cache(leads)
                _set_last_fetch_meta("live", None)
                return leads
            geoapify_reason = "Geoapify returned 0 matching places"
            print(f"[Geoapify] {geoapify_reason}; falling back to Nominatim.", flush=True)
        except requests.Timeout:
            geoapify_reason = f"Geoapify timed out after {GEOAPIFY_TIMEOUT_SECONDS}s"
            print(f"[Geoapify] TIMEOUT: {geoapify_reason}", flush=True)
            logger.warning("Geoapify timeout (%s / %s)", clean_city, clean_category)
        except requests.HTTPError as exc:
            status_code = exc.response.status_code if exc.response is not None else "HTTP error"
            geoapify_reason = f"Geoapify returned HTTP {status_code}"
            print(f"[Geoapify] HTTP ERROR: {geoapify_reason}", flush=True)
            logger.warning("Geoapify HTTP error (%s / %s): %s", clean_city, clean_category, geoapify_reason)
        except (requests.RequestException, ValueError, KeyError, TypeError) as exc:
            geoapify_reason = f"Geoapify error ({exc})"
            print(f"[Geoapify] ERROR: {geoapify_reason}", flush=True)
            logger.warning("Geoapify error (%s / %s): %s", clean_city, clean_category, exc)
    else:
        geoapify_reason = "GEOAPIFY_API_KEY not configured"
        print(f"[Geoapify] {geoapify_reason}; falling back to Nominatim.", flush=True)

    # 2. Secondary fallback: Nominatim direct search
    try:
        nominatim_leads = _search_leads_via_nominatim(clean_city, clean_category)
        if nominatim_leads:
            _write_cache(nominatim_leads)
            _set_last_fetch_meta("live", None)
            return nominatim_leads
        return _load_fallback_leads(
            clean_city,
            clean_category,
            f"{geoapify_reason}; Nominatim returned 0 places",
        )
    except requests.Timeout:
        reason = f"{geoapify_reason}; Nominatim timed out after {NOMINATIM_TIMEOUT_SECONDS}s"
        print(f"[Nominatim] TIMEOUT: {reason}", flush=True)
        logger.warning("Nominatim timeout (%s / %s)", clean_city, clean_category)
        return _load_fallback_leads(clean_city, clean_category, reason)
    except (requests.RequestException, ValueError) as exc:
        reason = f"{geoapify_reason}; Nominatim failed ({exc})"
        print(f"[Nominatim] ERROR: {reason}", flush=True)
        logger.warning("Nominatim failed (%s / %s): %s", clean_city, clean_category, exc)
        return _load_fallback_leads(clean_city, clean_category, reason)
