"""Supabase PostgreSQL CRM persistence with resilient /tmp/leads.json fallback."""

from __future__ import annotations

import json
import logging
import os
import tempfile
import uuid
from datetime import datetime, timezone
from typing import Any

from supabase import Client, create_client

logger = logging.getLogger(__name__)

VALID_STATUSES = ("New", "Contacted", "Replied", "Won")

LEAD_COLUMNS = {
    "id",
    "name",
    "category",
    "city",
    "address",
    "phone",
    "website",
    "score",
    "priority",
    "score_breakdown",
    "status",
    "recommended_package",
    "suggested_offer",
    "audit_points",
    "email_subject",
    "email_body",
    "whatsapp_message",
    "created_at",
}


def get_cache_path() -> str:
    """Return /tmp/leads.json for Vercel compatibility, with Windows fallback if needed."""
    primary = "/tmp/leads.json"
    try:
        os.makedirs("/tmp", exist_ok=True)
        return primary
    except OSError:
        return os.path.join(tempfile.gettempdir(), "leads.json")


def _get_supabase_client() -> Client | None:
    """Initialize Supabase client if credentials exist; otherwise return None."""
    url = (os.getenv("SUPABASE_URL") or "").strip()
    key = (os.getenv("SUPABASE_KEY") or "").strip()
    if not url or not key:
        return None
    try:
        return create_client(url, key)
    except Exception as exc:
        logger.warning("Unable to initialize Supabase client (%s); using /tmp/leads.json.", exc)
        return None


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _parse_json_field(value: Any, default: Any) -> Any:
    if value is None:
        return default
    if isinstance(value, (dict, list)):
        return value
    if isinstance(value, str):
        stripped = value.strip()
        if not stripped:
            return default
        try:
            return json.loads(stripped)
        except ValueError:
            return default
    return default


def _normalize_record(record: dict[str, Any]) -> dict[str, Any]:
    """Ensure every lead returned by storage has consistent types and schema keys."""
    return {
        "id": str(record.get("id") or ""),
        "name": str(record.get("name") or "").strip(),
        "category": str(record.get("category") or "").strip(),
        "city": str(record.get("city") or "").strip(),
        "address": str(record.get("address") or "").strip(),
        "phone": str(record.get("phone") or "").strip(),
        "website": str(record.get("website") or "").strip(),
        "score": int(record.get("score") or 0),
        "priority": str(record.get("priority") or "Low Priority"),
        "score_breakdown": _parse_json_field(record.get("score_breakdown"), {}),
        "status": str(record.get("status") or "New"),
        "recommended_package": record.get("recommended_package") or None,
        "suggested_offer": record.get("suggested_offer") or None,
        "audit_points": _parse_json_field(record.get("audit_points"), []),
        "email_subject": record.get("email_subject") or None,
        "email_body": record.get("email_body") or None,
        "whatsapp_message": record.get("whatsapp_message") or None,
        "created_at": str(record.get("created_at") or ""),
    }


def _read_local_leads() -> list[dict[str, Any]]:
    """Read lead records from /tmp/leads.json safely."""
    cache_path = get_cache_path()
    if not os.path.exists(cache_path):
        return []
    try:
        with open(cache_path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if isinstance(data, list):
            return [_normalize_record(item) for item in data if isinstance(item, dict) and item.get("name")]
        if isinstance(data, dict) and isinstance(data.get("leads"), list):
            return [_normalize_record(item) for item in data["leads"] if isinstance(item, dict) and item.get("name")]
    except (OSError, ValueError, TypeError) as exc:
        logger.warning("Failed reading local cache %s: %s", cache_path, exc)
    return []


def _write_local_leads(records: list[dict[str, Any]]) -> None:
    """Persist normalized lead records to /tmp/leads.json."""
    cache_path = get_cache_path()
    cleaned = [{k: v for k, v in _normalize_record(r).items() if k in LEAD_COLUMNS} for r in records]
    try:
        with open(cache_path, "w", encoding="utf-8") as fh:
            json.dump(cleaned, fh, indent=2, ensure_ascii=False)
    except OSError as exc:
        logger.warning("Failed writing local cache %s: %s", cache_path, exc)


def _dedupe_key(lead: dict[str, Any]) -> tuple[str, str]:
    return (
        str(lead.get("name") or "").strip().lower(),
        str(lead.get("city") or "").strip().lower(),
    )


def _upsert_local(leads: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Upsert leads in /tmp/leads.json by (name, city) and return the upserted rows."""
    existing = _read_local_leads()
    by_key: dict[tuple[str, str], dict[str, Any]] = {}
    for row in existing:
        if not row.get("id"):
            row["id"] = str(uuid.uuid4())
        if not row.get("created_at"):
            row["created_at"] = _utc_now_iso()
        key = _dedupe_key(row)
        if key[0]:
            by_key[key] = row

    result: list[dict[str, Any]] = []
    for lead in leads:
        key = _dedupe_key(lead)
        if not key[0]:
            continue
        if key in by_key:
            current = by_key[key]
            updated = {
                **current,
                "name": str(lead.get("name") or current["name"]).strip(),
                "category": str(lead.get("category") or current["category"]).strip(),
                "city": str(lead.get("city") or current["city"]).strip(),
                "address": str(lead.get("address") or "").strip(),
                "phone": str(lead.get("phone") or "").strip(),
                "website": str(lead.get("website") or "").strip(),
                "score": int(lead.get("score") or 0),
                "priority": str(lead.get("priority") or "Low Priority"),
                "score_breakdown": lead.get("score_breakdown") or {},
            }
            by_key[key] = updated
            result.append(_normalize_record(updated))
        else:
            new_row = _normalize_record(
                {
                    **lead,
                    "id": str(lead.get("id") or uuid.uuid4()),
                    "status": lead.get("status") or "New",
                    "created_at": lead.get("created_at") or _utc_now_iso(),
                }
            )
            by_key[key] = new_row
            result.append(new_row)

    _write_local_leads(list(by_key.values()))
    return result


def upsert_leads(leads: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Upsert scored leads on (name, city) into Supabase, falling back to /tmp/leads.json."""
    if not leads:
        return []

    client = _get_supabase_client()
    if client is None:
        logger.warning("Supabase credentials not configured; saving leads to /tmp/leads.json.")
        return _upsert_local(leads)

    try:
        existing_resp = client.table("leads").select("*").execute()
        existing_rows = existing_resp.data or []
        existing_map: dict[tuple[str, str], dict[str, Any]] = {
            _dedupe_key(row): row for row in existing_rows if row.get("name")
        }

        saved: list[dict[str, Any]] = []
        seen_batch: set[tuple[str, str]] = set()

        for lead in leads:
            key = _dedupe_key(lead)
            if not key[0] or key in seen_batch:
                continue
            seen_batch.add(key)

            core_payload = {
                "name": str(lead.get("name") or "").strip(),
                "category": str(lead.get("category") or "").strip(),
                "city": str(lead.get("city") or "").strip(),
                "address": str(lead.get("address") or "").strip(),
                "phone": str(lead.get("phone") or "").strip(),
                "website": str(lead.get("website") or "").strip(),
                "score": int(lead.get("score") or 0),
                "priority": str(lead.get("priority") or "Low Priority"),
                "score_breakdown": lead.get("score_breakdown") or {},
            }

            if key in existing_map:
                existing_id = existing_map[key]["id"]
                resp = (
                    client.table("leads")
                    .update(core_payload)
                    .eq("id", existing_id)
                    .execute()
                )
                row = (resp.data or [None])[0] or {**existing_map[key], **core_payload}
                saved.append(_normalize_record(row))
            else:
                insert_payload = {**core_payload, "status": "New"}
                try:
                    resp = client.table("leads").insert(insert_payload).execute()
                except Exception as insert_exc:
                    # Handle tables where id lacks a database default
                    if "id" in str(insert_exc).lower():
                        insert_payload["id"] = str(uuid.uuid4())
                        resp = client.table("leads").insert(insert_payload).execute()
                    else:
                        raise
                row = (resp.data or [None])[0] or insert_payload
                normalized = _normalize_record(row)
                existing_map[key] = normalized
                saved.append(normalized)

        # Keep local fallback cache warm without blocking on write issues
        _upsert_local(saved)
        return saved
    except Exception as exc:
        logger.warning("Supabase upsert failed (%s); falling back to /tmp/leads.json.", exc)
        return _upsert_local(leads)


def get_leads(status: str | None = None, priority: str | None = None) -> list[dict[str, Any]]:
    """Fetch saved leads filtered by optional status and priority."""
    clean_status = status.strip() if status and status.strip().lower() != "all" else None
    clean_priority = priority.strip() if priority and priority.strip().lower() != "all" else None

    client = _get_supabase_client()
    if client is not None:
        try:
            query = client.table("leads").select("*")
            if clean_status:
                query = query.eq("status", clean_status)
            if clean_priority:
                query = query.eq("priority", clean_priority)
            resp = query.order("score", desc=True).order("created_at", desc=True).execute()
            return [_normalize_record(row) for row in (resp.data or [])]
        except Exception as exc:
            logger.warning("Supabase get_leads failed (%s); falling back to /tmp/leads.json.", exc)

    local = _read_local_leads()
    if clean_status:
        local = [r for r in local if r.get("status", "").lower() == clean_status.lower()]
    if clean_priority:
        local = [r for r in local if r.get("priority", "").lower() == clean_priority.lower()]
    local.sort(key=lambda r: (int(r.get("score") or 0), r.get("created_at") or ""), reverse=True)
    return local


def get_lead_by_id(lead_id: str) -> dict[str, Any] | None:
    """Fetch a single lead record by id from Supabase or /tmp/leads.json."""
    target_id = str(lead_id or "").strip()
    if not target_id:
        return None

    client = _get_supabase_client()
    if client is not None:
        try:
            resp = client.table("leads").select("*").eq("id", target_id).limit(1).execute()
            rows = resp.data or []
            if rows:
                return _normalize_record(rows[0])
        except Exception as exc:
            logger.warning("Supabase get_lead_by_id failed (%s); checking /tmp/leads.json.", exc)

    for row in _read_local_leads():
        if str(row.get("id")) == target_id:
            return row
    return None


def update_lead_pitch(lead_id: str, pitch_data: dict[str, Any]) -> dict[str, Any] | None:
    """Persist generated AI pitch fields for a lead in Supabase or /tmp/leads.json."""
    target_id = str(lead_id or "").strip()
    if not target_id:
        return None

    pitch_fields = {
        "recommended_package": pitch_data.get("recommended_package"),
        "suggested_offer": pitch_data.get("suggested_offer"),
        "audit_points": pitch_data.get("audit_points") or [],
        "email_subject": pitch_data.get("email_subject"),
        "email_body": pitch_data.get("email_body"),
        "whatsapp_message": pitch_data.get("whatsapp_message"),
    }

    client = _get_supabase_client()
    if client is not None:
        try:
            resp = (
                client.table("leads")
                .update(pitch_fields)
                .eq("id", target_id)
                .execute()
            )
            rows = resp.data or []
            if rows:
                updated = _normalize_record(rows[0])
                _upsert_local([updated])
                return updated
        except Exception as exc:
            logger.warning("Supabase update_lead_pitch failed (%s); updating /tmp/leads.json.", exc)

    local = _read_local_leads()
    for idx, row in enumerate(local):
        if str(row.get("id")) == target_id:
            local[idx] = _normalize_record({**row, **pitch_fields})
            _write_local_leads(local)
            return local[idx]
    return None


def update_lead_status(lead_id: str, status: str) -> dict[str, Any] | None:
    """Update CRM pipeline status for a lead in Supabase or /tmp/leads.json."""
    target_id = str(lead_id or "").strip()
    if not target_id or status not in VALID_STATUSES:
        return None

    client = _get_supabase_client()
    if client is not None:
        try:
            resp = (
                client.table("leads")
                .update({"status": status})
                .eq("id", target_id)
                .execute()
            )
            rows = resp.data or []
            if rows:
                updated = _normalize_record(rows[0])
                _upsert_local([updated])
                return updated
        except Exception as exc:
            logger.warning("Supabase update_lead_status failed (%s); updating /tmp/leads.json.", exc)

    local = _read_local_leads()
    for idx, row in enumerate(local):
        if str(row.get("id")) == target_id:
            local[idx] = _normalize_record({**row, "status": status})
            _write_local_leads(local)
            return local[idx]
    return None
