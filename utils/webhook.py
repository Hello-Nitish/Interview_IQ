"""
utils/webhook.py
Optional webhook: sends one session's export JSON to a URL the user configured.

It only runs when the user asks (never automatically), because it sends candidate data off this
computer. Safeguards: https only (http only for localhost), no redirects, no link-local addresses
(cloud metadata), 10 s timeout, 5 MB cap, optional HMAC-SHA256 signature so the receiver can verify
the sender, and an audit entry that records the host and result, never the URL query or secret.
"""

from __future__ import annotations

import hashlib
import hmac
import http.client
import ipaddress
import json
import socket
import urllib.error
import urllib.request
from typing import Any, Dict, Optional
from urllib.parse import urlsplit

from utils.audit_log import audit
from utils.data_retention import _ensure_settings_table
from utils.database import DatabaseManager

TIMEOUT_SECONDS = 10
MAX_BYTES = 5 * 1024 * 1024
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}


class WebhookError(Exception):
    pass


def validate_url(url: str) -> str:
    try:
        return _validate(url)
    except ValueError:  # bad brackets, port out of range, host label too long
        raise WebhookError("That is not a valid webhook URL.")


def _validate(url: str) -> str:
    parts = urlsplit((url or "").strip())
    host = (parts.hostname or "").lower()
    if parts.scheme not in ("https", "http") or not host:
        raise WebhookError("Webhook URL must start with https://")
    if parts.scheme == "http" and host not in LOCAL_HOSTS:
        raise WebhookError("Plain http is only allowed for localhost. Use https://")
    if parts.username or parts.password:
        raise WebhookError("Do not put credentials in the URL. Use the signing secret instead.")
    try:
        infos = socket.getaddrinfo(host, parts.port or (443 if parts.scheme == "https" else 80), proto=socket.IPPROTO_TCP)
    except socket.gaierror:
        raise WebhookError("Could not resolve the webhook host.")
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_link_local or ip.is_unspecified or ip.is_multicast:
            raise WebhookError("That address is not allowed (link-local or unspecified).")
    return parts.geturl()


def get_settings() -> Dict[str, Any]:
    DatabaseManager.init_db()
    with DatabaseManager.get_connection() as conn:
        _ensure_settings_table(conn)
        rows = {r["key"]: r["value"] for r in conn.execute(
            "SELECT key, value FROM app_settings WHERE key IN ('webhook_url', 'webhook_secret')")}
    host = urlsplit(rows["webhook_url"]).hostname if rows.get("webhook_url") else None
    return {"configured": bool(rows.get("webhook_url")), "host": host, "has_secret": bool(rows.get("webhook_secret"))}


def save_settings(url: Optional[str], secret: Optional[str] = None) -> Dict[str, Any]:
    """An empty url clears the webhook. The secret is write-only: it is never returned."""
    DatabaseManager.init_db()
    with DatabaseManager.get_connection() as conn:
        _ensure_settings_table(conn)
        if not url:
            conn.execute("DELETE FROM app_settings WHERE key IN ('webhook_url', 'webhook_secret')")
            audit("webhook_cleared")
            return get_settings()
        clean = validate_url(url)
        conn.execute("INSERT INTO app_settings(key, value) VALUES('webhook_url', ?) "
                     "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (clean,))
        if secret is not None:
            if secret:
                conn.execute("INSERT INTO app_settings(key, value) VALUES('webhook_secret', ?) "
                             "ON CONFLICT(key) DO UPDATE SET value = excluded.value", (secret,))
            else:
                conn.execute("DELETE FROM app_settings WHERE key = 'webhook_secret'")
    audit("webhook_configured", host=urlsplit(clean).hostname)
    return get_settings()


def sign(body: bytes, secret: str) -> str:
    return "sha256=" + hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):  # a redirect could send the data somewhere unreviewed
        return None


def send(payload: Dict[str, Any], session_id: str = "") -> Dict[str, Any]:
    DatabaseManager.init_db()
    with DatabaseManager.get_connection() as conn:
        _ensure_settings_table(conn)
        rows = {r["key"]: r["value"] for r in conn.execute(
            "SELECT key, value FROM app_settings WHERE key IN ('webhook_url', 'webhook_secret')")}
    url = rows.get("webhook_url")
    if not url:
        raise WebhookError("No webhook is configured.")
    url = validate_url(url)  # re-check: DNS may have changed since it was saved
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    if len(body) > MAX_BYTES:
        raise WebhookError("Export is too large for the webhook.")
    headers = {"Content-Type": "application/json", "User-Agent": "InterviewIQ-Webhook/1",
               "X-InterviewIQ-Event": "session.exported"}
    if rows.get("webhook_secret"):
        headers["X-InterviewIQ-Signature"] = sign(body, rows["webhook_secret"])
    request = urllib.request.Request(url, data=body, headers=headers, method="POST")
    opener = urllib.request.build_opener(_NoRedirect)
    host = urlsplit(url).hostname
    try:
        with opener.open(request, timeout=TIMEOUT_SECONDS) as resp:  # nosec B310: scheme validated above
            status = resp.status
    except urllib.error.HTTPError as e:
        status = e.code
    except (urllib.error.URLError, TimeoutError, OSError, ValueError, http.client.HTTPException) as e:
        audit("webhook_failed", host=host, session_id=session_id, error=type(e).__name__)
        raise WebhookError(f"Could not reach the webhook ({type(e).__name__}).")
    audit("webhook_sent", host=host, session_id=session_id, status=status, bytes=len(body))
    return {"status": status, "ok": 200 <= status < 300, "host": host}
