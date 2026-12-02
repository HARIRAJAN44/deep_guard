"""
Persistent local store -- keeps DeepGuard users, API keys, analyses, usage, and OTPs
in memory AND synced to disk (backend/data/deepguard_store.json) so data survives
terminal closes and server restarts.
"""
import asyncio
import json
import logging
import threading
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

logger = logging.getLogger(__name__)

_STORE_PATH = Path(__file__).resolve().parents[2] / "data" / "deepguard_store.json"
_FILE_LOCK = threading.Lock()
_DATETIME_FIELDS = {
    "created_at",
    "updated_at",
    "last_login_at",
    "expires_at",
    "consented_at",
    "last_used_at",
    "revoked_at",
    "deleted_at",
    "timestamp",
}

# -- Auto-increment ID counters ------------------------------------------------
_counters: dict[str, int] = {
    "user": 0,
    "api_key": 0,
    "analysis": 0,
    "usage": 0,
    "otp": 0,
}

# -- Data tables ---------------------------------------------------------------
users: dict[str, dict] = {}
users_by_email: dict[str, str] = {}
otps: dict[tuple, dict] = {}
api_keys: dict[str, dict] = {}
api_keys_by_hash: dict[str, str] = {}
analyses: dict[str, dict] = {}
usage: list[dict] = []

_lock = asyncio.Lock()


def _serialize_value(val: Any) -> Any:
    if isinstance(val, datetime):
        return val.isoformat()
    if isinstance(val, dict):
        return {k: _serialize_value(v) for k, v in val.items()}
    if isinstance(val, list):
        return [_serialize_value(v) for v in val]
    return val


def _deserialize_row(row: dict) -> dict:
    out = {}
    for k, v in row.items():
        if k in _DATETIME_FIELDS and isinstance(v, str):
            try:
                out[k] = datetime.fromisoformat(v)
            except ValueError:
                out[k] = v
        else:
            out[k] = v
    return out


def _save_store() -> None:
    with _FILE_LOCK:
        try:
            _STORE_PATH.parent.mkdir(parents=True, exist_ok=True)
            payload = {
                "counters": _counters,
                "users": {k: _serialize_value(v) for k, v in users.items()},
                "users_by_email": users_by_email,
                "otps": {f"{k[0]}|{k[1]}": _serialize_value(v) for k, v in otps.items()},
                "api_keys": {k: _serialize_value(v) for k, v in api_keys.items()},
                "api_keys_by_hash": api_keys_by_hash,
                "analyses": {k: _serialize_value(v) for k, v in analyses.items()},
                "usage": [_serialize_value(u) for u in usage],
            }
            tmp_path = _STORE_PATH.with_suffix(".tmp")
            tmp_path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
            tmp_path.replace(_STORE_PATH)
        except Exception as exc:
            logger.error("Failed to persist DeepGuard store: %s", exc)


def _load_store() -> None:
    if not _STORE_PATH.exists():
        return
    try:
        raw = json.loads(_STORE_PATH.read_text(encoding="utf-8"))
        _counters.update(raw.get("counters", {}))
        users.clear()
        for k, v in raw.get("users", {}).items():
            users[k] = _deserialize_row(v)
        users_by_email.clear()
        users_by_email.update(raw.get("users_by_email", {}))
        otps.clear()
        for k, v in raw.get("otps", {}).items():
            if "|" in k:
                email_part, purpose_part = k.split("|", 1)
                otps[(email_part, purpose_part)] = _deserialize_row(v)
        api_keys.clear()
        for k, v in raw.get("api_keys", {}).items():
            api_keys[k] = _deserialize_row(v)
        api_keys_by_hash.clear()
        api_keys_by_hash.update(raw.get("api_keys_by_hash", {}))
        analyses.clear()
        for k, v in raw.get("analyses", {}).items():
            analyses[k] = _deserialize_row(v)
        usage.clear()
        for u in raw.get("usage", []):
            usage.append(_deserialize_row(u))
        logger.info(
            "Loaded persistent DeepGuard store (%d users, %d keys, %d analyses)",
            len(users), len(api_keys), len(analyses),
        )
    except Exception as exc:
        logger.error("Failed to load DeepGuard store from %s: %s", _STORE_PATH, exc)


_load_store()


def _next_id(table: str) -> str:
    _counters[table] += 1
    return str(_counters[table])


# -- User helpers --------------------------------------------------------------

def get_user_by_email(email: str) -> Optional[dict]:
    uid = users_by_email.get(email.lower())
    if uid is None:
        return None
    return users.get(uid)


def get_user_by_id(user_id: str) -> Optional[dict]:
    return users.get(str(user_id))


def create_user(email: str, name: str, password_hash: str) -> str:
    """Insert a new user row. Returns user_id (str)."""
    user_id = _next_id("user")
    now = datetime.now(timezone.utc)
    users[user_id] = {
        "id": user_id,
        "email": email.lower(),
        "name": name.strip(),
        "password_hash": password_hash,
        "email_verified": False,
        "is_active": True,
        "is_admin": False,
        "plan": "free",
        "monthly_limit": 100,
        "created_at": now,
        "updated_at": now,
        "last_login_at": None,
    }
    users_by_email[email.lower()] = user_id
    _save_store()
    return user_id


def update_user(user_id: str, **kwargs: Any) -> None:
    if user_id in users:
        users[user_id].update(kwargs)
        users[user_id]["updated_at"] = datetime.now(timezone.utc)
        _save_store()


# -- OTP helpers ---------------------------------------------------------------

def get_otp(email: str, purpose: str) -> Optional[dict]:
    return otps.get((email.lower(), purpose))


def upsert_otp(email: str, purpose: str, otp_hash: str, expires_at: datetime) -> None:
    now = datetime.now(timezone.utc)
    otps[(email.lower(), purpose)] = {
        "email": email.lower(),
        "purpose": purpose,
        "otp_hash": otp_hash,
        "attempts": 0,
        "created_at": now,
        "expires_at": expires_at,
    }
    _save_store()


def increment_otp_attempts(email: str, purpose: str) -> None:
    key = (email.lower(), purpose)
    if key in otps:
        otps[key]["attempts"] += 1
        _save_store()


def delete_otp(email: str, purpose: str) -> None:
    if otps.pop((email.lower(), purpose), None) is not None:
        _save_store()


# -- API Key helpers -----------------------------------------------------------

def create_api_key_record(
    user_id: str,
    name: str,
    environment: str,
    prefix: str,
    key_hash: str,
    retention: str,
    allow_model_improvement: bool,
) -> str:
    """Insert a new API key row. Returns key_id (str)."""
    key_id = _next_id("api_key")
    now = datetime.now(timezone.utc)
    api_keys[key_id] = {
        "id": key_id,
        "user_id": str(user_id),
        "name": name,
        "environment": environment,
        "prefix": prefix,
        "key_hash": key_hash,
        "status": "active",
        "retention": retention,
        "allow_model_improvement": allow_model_improvement,
        "policy_version": "1.0",
        "consented_at": now,
        "total_requests": 0,
        "successful_requests": 0,
        "failed_requests": 0,
        "plan": "free",
        "monthly_limit": 100,
        "requests_this_month": 0,
        "created_at": now,
        "last_used_at": None,
        "revoked_at": None,
    }
    api_keys_by_hash[key_hash] = key_id
    _save_store()
    return key_id


def get_api_key_by_hash(key_hash: str) -> Optional[dict]:
    key_id = api_keys_by_hash.get(key_hash)
    if key_id is None:
        return None
    return api_keys.get(key_id)


def get_api_key_by_id(key_id: str) -> Optional[dict]:
    return api_keys.get(str(key_id))


def list_api_keys_for_user(user_id: str) -> list[dict]:
    return sorted(
        [k for k in api_keys.values() if k["user_id"] == str(user_id)],
        key=lambda k: k["created_at"],
        reverse=True,
    )


def update_api_key(key_id: str, **kwargs: Any) -> None:
    if str(key_id) in api_keys:
        api_keys[str(key_id)].update(kwargs)
        _save_store()


# -- Analysis helpers ----------------------------------------------------------

def store_analysis(request_id: str, data: dict) -> None:
    analyses[request_id] = data
    _save_store()


def get_analysis(request_id: str) -> Optional[dict]:
    return analyses.get(request_id)


def list_analyses_for_user(
    user_id: str,
    assessment_filter: Optional[str] = None,
    api_key_filter: Optional[str] = None,
) -> list[dict]:
    rows = [
        a for a in analyses.values()
        if a.get("user_id") == user_id and a.get("deleted_at") is None
    ]
    if assessment_filter:
        rows = [r for r in rows if r.get("assessment") == assessment_filter]
    if api_key_filter:
        rows = [r for r in rows if r.get("api_key_id") == api_key_filter]
    return sorted(rows, key=lambda r: r.get("created_at", datetime.min), reverse=True)


def soft_delete_analysis(request_id: str) -> None:
    if request_id in analyses:
        analyses[request_id]["deleted_at"] = datetime.now(timezone.utc)
        analyses[request_id]["storage_path"] = None
        _save_store()


# -- Usage helpers -------------------------------------------------------------

def record_usage(
    user_id: Optional[str],
    api_key_id: Optional[str],
    request_id: str,
    assessment: str,
    processing_time_ms: int,
    success: bool,
) -> None:
    now = datetime.now(timezone.utc)
    usage.append({
        "id": _next_id("usage"),
        "user_id": user_id,
        "api_key_id": api_key_id,
        "request_id": request_id,
        "assessment": assessment,
        "processing_time_ms": processing_time_ms,
        "success": success,
        "date": now.date().isoformat(),
        "timestamp": now,
    })
    _save_store()


def get_usage_for_user(
    user_id: str,
    since: datetime,
    api_key_filter: Optional[str] = None,
) -> list[dict]:
    rows = [
        u for u in usage
        if u.get("user_id") == user_id and u.get("timestamp", datetime.min) >= since
    ]
    if api_key_filter:
        rows = [r for r in rows if r.get("api_key_id") == api_key_filter]
    return sorted(rows, key=lambda r: r.get("timestamp", datetime.min), reverse=True)
