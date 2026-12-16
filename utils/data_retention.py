"""
utils/data_retention.py
Phase E: delete stored candidate data and apply a retention period.

What counts as candidate data: the sessions table and everything that cascades from it
(fit evaluations, test attempts, readiness reports, snapshots, curriculum plans), the session JSON
files in data/sessions, and the Gemini response cache (model output derived from resume text).
A user row (name, email) is removed once it has no session left.

Retention: once a retention period has been chosen in settings, sessions not updated for that many
days are deleted when the sidecar starts. 90 days is the suggested value, but nothing is deleted
automatically until the user has saved a choice (so an upgrade never purges existing data on its
own). 0 keeps data until you delete it. The setting lives in the app_settings table.
Every deletion is written to the audit log (counts and ids only, never content).
"""

from __future__ import annotations

import os
import re
from datetime import datetime, timedelta
from typing import Any, Dict, List

from utils.audit_log import audit
from utils.database import DatabaseManager
from utils.gemini_cache import GeminiCache
from utils.session_manager import SessionManager

DEFAULT_RETENTION_DAYS = 90
MAX_RETENTION_DAYS = 3650
SESSION_ID = re.compile(r"^[A-Za-z0-9_-]{1,80}$")


def _ensure_settings_table(conn) -> None:
    conn.execute("CREATE TABLE IF NOT EXISTS app_settings (key TEXT PRIMARY KEY, value TEXT NOT NULL)")


def get_retention() -> Dict[str, Any]:
    """{'days': int, 'configured': bool}. Unconfigured shows the suggested 90 days and purges nothing."""
    DatabaseManager.init_db()
    with DatabaseManager.get_connection() as conn:
        _ensure_settings_table(conn)
        row = conn.execute("SELECT value FROM app_settings WHERE key = 'retention_days'").fetchone()
    try:
        return {"days": int(row["value"]), "configured": True} if row else {"days": DEFAULT_RETENTION_DAYS, "configured": False}
    except (TypeError, ValueError):
        return {"days": DEFAULT_RETENTION_DAYS, "configured": False}


def get_retention_days() -> int:
    return get_retention()["days"]


def set_retention_days(days: int) -> int:
    days = int(days)
    if days < 0 or days > MAX_RETENTION_DAYS:
        raise ValueError(f"Retention must be between 0 (keep until deleted) and {MAX_RETENTION_DAYS} days.")
    DatabaseManager.init_db()
    with DatabaseManager.get_connection() as conn:
        _ensure_settings_table(conn)
        conn.execute("INSERT INTO app_settings(key, value) VALUES('retention_days', ?) "
                     "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (str(days),))
    audit("retention_changed", days=days)
    return days


def _forget_orphan_users(conn) -> None:
    conn.execute("DELETE FROM users WHERE user_id NOT IN "
                 "(SELECT user_id FROM sessions WHERE user_id IS NOT NULL)")


def _remove_file(session_id: str) -> bool:
    path = os.path.join(SessionManager.SESSIONS_DIR, session_id + ".json")
    try:
        os.remove(path)
        return True
    except FileNotFoundError:
        return False


def delete_session(session_id: str) -> Dict[str, Any]:
    """Deletes one session everywhere. Raises ValueError for an id that is not a plain session id."""
    if not SESSION_ID.match(session_id or ""):
        raise ValueError("Invalid session id.")
    DatabaseManager.init_db()
    with DatabaseManager.get_connection() as conn:
        cur = conn.execute("DELETE FROM sessions WHERE session_id = ?", (session_id,))
        in_db = cur.rowcount > 0
        _forget_orphan_users(conn)
    in_file = _remove_file(session_id)
    result = {"session_id": session_id, "deleted": in_db or in_file, "database": in_db, "file": in_file}
    if result["deleted"]:
        audit("session_deleted", session_id=session_id)
    return result


def _delete_where(cutoff_iso: str) -> List[str]:
    with DatabaseManager.get_connection() as conn:
        ids = [r["session_id"] for r in conn.execute(
            "SELECT session_id FROM sessions WHERE updated_at < ?", (cutoff_iso,))]
    return ids


def purge_older_than(days: int) -> Dict[str, Any]:
    """Deletes sessions not updated for `days` days, plus cached responses of the same age."""
    if days <= 0:
        return {"purged": 0, "days": days}
    DatabaseManager.init_db()
    cutoff = (datetime.now() - timedelta(days=days)).isoformat()
    ids = _delete_where(cutoff)
    for sid in ids:
        if SESSION_ID.match(sid):
            delete_session(sid)
    with DatabaseManager.get_connection() as conn:
        cache = conn.execute("DELETE FROM api_response_cache WHERE created_at < ?", (cutoff,)).rowcount
    # Session files with no database row (older runs) are removed by age too.
    orphans = 0
    sessions_dir = SessionManager.SESSIONS_DIR
    if os.path.isdir(sessions_dir):
        limit = (datetime.now() - timedelta(days=days)).timestamp()
        for name in os.listdir(sessions_dir):
            full = os.path.join(sessions_dir, name)
            if name.endswith(".json") and os.path.getmtime(full) < limit:
                os.remove(full)
                orphans += 1
    audit("data_purged", scope="retention", days=days, sessions=len(ids), cache_rows=cache, orphan_files=orphans)
    return {"purged": len(ids), "cache_rows": cache, "orphan_files": orphans, "days": days}


def delete_all() -> Dict[str, Any]:
    """Deletes every stored session, session file and cached response."""
    DatabaseManager.init_db()
    with DatabaseManager.get_connection() as conn:
        sessions = conn.execute("DELETE FROM sessions").rowcount
        cache = conn.execute("DELETE FROM api_response_cache").rowcount
        conn.execute("DELETE FROM users")
    GeminiCache.clear()          # the in-memory copy
    DatabaseManager.compact()    # deleted text otherwise stays readable in the file
    files = 0
    sessions_dir = SessionManager.SESSIONS_DIR
    if os.path.isdir(sessions_dir):
        for name in os.listdir(sessions_dir):
            if name.endswith(".json"):
                os.remove(os.path.join(sessions_dir, name))
                files += 1
    audit("data_purged", scope="all", sessions=sessions, cache_rows=cache, files=files)
    return {"sessions": sessions, "cache_rows": cache, "files": files}


def preview_purge(days: int) -> Dict[str, Any]:
    """What purge_older_than(days) would delete, without deleting anything."""
    DatabaseManager.init_db()
    cutoff = (datetime.now() - timedelta(days=days)).isoformat()
    with DatabaseManager.get_connection() as conn:
        total = conn.execute("SELECT COUNT(*) AS n FROM sessions").fetchone()["n"]
        old = conn.execute("SELECT COUNT(*) AS n FROM sessions WHERE updated_at < ?", (cutoff,)).fetchone()["n"]
    return {"total_sessions": total, "older_than_cutoff": old, "days": days}


def run_startup_retention() -> Dict[str, Any]:
    """Applies the saved retention period. Never raises: startup must not fail because of cleanup."""
    try:
        setting = get_retention()
        if not setting["configured"] or setting["days"] <= 0:
            return {"purged": 0, "days": setting["days"], "configured": setting["configured"]}
        return purge_older_than(setting["days"])
    except Exception as e:
        return {"purged": 0, "error": str(e)[:200]}
