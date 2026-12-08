"""
utils/audit_log.py
Append-only security audit log (readiness item S10).

Each line is one JSON record: time (UTC), event name and a few metadata fields. Records never hold
secrets (API keys, bearer tokens) or candidate text; callers pass metadata only, and values are
truncated. The file sits next to the database (data/audit.log), or at INTERVIEWIQ_AUDIT_LOG. It
rotates once at 1 MB to audit.log.1.

Events: auth_failure, api_key_validated, session_deleted, data_purged.
"""

from __future__ import annotations

import json
import os
import threading
from datetime import datetime, timezone
from typing import Any

MAX_BYTES = 1024 * 1024
MAX_FIELD_CHARS = 200
_lock = threading.Lock()


def audit_log_path() -> str:
    explicit = os.environ.get("INTERVIEWIQ_AUDIT_LOG")
    if explicit:
        return explicit
    from utils.database import DatabaseManager
    return os.path.join(os.path.dirname(DatabaseManager.DB_PATH), "audit.log")


def _clean(value: Any) -> Any:
    if isinstance(value, (bool, int, float)) or value is None:
        return value
    return str(value)[:MAX_FIELD_CHARS]


def audit(event: str, **fields: Any) -> None:
    """Writes one audit record. Never raises: auditing must not break the request it describes."""
    record = {"ts": datetime.now(timezone.utc).isoformat(timespec="seconds"), "event": event}
    record.update({k: _clean(v) for k, v in fields.items() if v is not None})
    try:
        path = audit_log_path()
        os.makedirs(os.path.dirname(path) or ".", exist_ok=True)
        with _lock:
            if os.path.exists(path) and os.path.getsize(path) > MAX_BYTES:
                os.replace(path, path + ".1")
            with open(path, "a", encoding="utf-8") as fh:
                fh.write(json.dumps(record, ensure_ascii=False) + "\n")
    except Exception:
        pass
