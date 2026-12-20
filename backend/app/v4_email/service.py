"""Offline-safe EmailService with SQLite outbox default and optional stdlib SMTP.

Pure Python stdlib (zero FastAPI/Starlette imports, zero external packages).
"""

from __future__ import annotations

import smtplib
import threading
from datetime import datetime, timezone
from email.message import EmailMessage
from typing import Any, Optional

from app.config import get_email_mode, get_smtp_settings
from app.domain.errors import NotFoundError
from app.v4_email.store import V4EmailStore

_SMTP_TIMEOUT_SECONDS = 10
_MAX_ERROR_MESSAGE_LEN = 500


def _utc_now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class EmailService:
    """Queues emails to SQLite `email_outbox` and optionally delivers via stdlib SMTP."""

    def __init__(self, store: V4EmailStore) -> None:
        self._store = store
        self._threads_lock = threading.Lock()
        self._active_threads: set[threading.Thread] = set()

    def queue_email(
        self,
        *,
        recipient_email: Optional[str],
        recipient_name: str = "",
        category: str,
        subject: str,
        body: str,
        event_id: Optional[str] = None,
    ) -> Optional[dict[str, Any]]:
        clean_email = (recipient_email or "").strip()
        if not clean_email or "@" not in clean_email:
            return None

        mode = get_email_mode()
        initial_status = "queued" if mode == "smtp" else "outbox"
        record = self._store.insert_email(
            event_id=(event_id or "").strip() or None,
            recipient_email=clean_email,
            recipient_name=(recipient_name or "").strip(),
            category=(category or "").strip() or "system",
            subject=(subject or "").strip() or "Notification",
            body=body or "",
            status=initial_status,
            error_message=None,
            sent_at=None,
        )

        if mode == "smtp":
            email_id = int(record["id"])
            thread = threading.Thread(
                target=self._deliver_smtp_thread,
                args=(email_id, clean_email, record["subject"], record["body"]),
                daemon=True,
                name=f"nell-smtp-{email_id}",
            )
            with self._threads_lock:
                self._active_threads.add(thread)
            thread.start()

        return record

    def wait_for_pending(self, timeout: float = 2.0) -> None:
        """Wait for any in-flight daemon SMTP delivery threads (used in tests)."""
        with self._threads_lock:
            threads = list(self._active_threads)
        for thread in threads:
            thread.join(timeout=timeout)

    def _deliver_smtp_thread(
        self,
        email_id: int,
        recipient_email: str,
        subject: str,
        body: str,
    ) -> None:
        try:
            self._deliver_smtp_sync(email_id, recipient_email, subject, body)
        finally:
            current = threading.current_thread()
            with self._threads_lock:
                self._active_threads.discard(current)

    def _deliver_smtp_sync(
        self,
        email_id: int,
        recipient_email: str,
        subject: str,
        body: str,
    ) -> dict[str, Any]:
        settings = get_smtp_settings()
        host = str(settings["host"] or "").strip()
        port = int(settings["port"])
        user = str(settings["user"] or "")
        password = str(settings["password"] or "")
        sender = str(settings["from_addr"] or "noreply@winter-almanac.local")
        use_tls = bool(settings["use_tls"])

        msg = EmailMessage()
        msg["From"] = sender
        msg["To"] = recipient_email
        msg["Subject"] = subject
        msg.set_content(body)

        try:
            if not host:
                raise RuntimeError("SMTP_HOST is not configured.")
            if port == 465:
                with smtplib.SMTP_SSL(host, port, timeout=_SMTP_TIMEOUT_SECONDS) as client:
                    if user:
                        client.login(user, password)
                    client.send_message(msg)
            else:
                with smtplib.SMTP(host, port, timeout=_SMTP_TIMEOUT_SECONDS) as client:
                    if use_tls:
                        client.starttls()
                    if user:
                        client.login(user, password)
                    client.send_message(msg)
            updated = self._store.update_email_delivery(
                email_id,
                status="sent",
                error_message=None,
                sent_at=_utc_now_iso(),
            )
        except Exception as exc:
            updated = self._store.update_email_delivery(
                email_id,
                status="failed",
                error_message=str(exc)[:_MAX_ERROR_MESSAGE_LEN],
                sent_at=None,
            )

        if updated is not None:
            return updated
        fallback = self._store.get_email(email_id)
        assert fallback is not None
        return fallback

    def list_outbox(
        self,
        *,
        status: Optional[str] = None,
        category: Optional[str] = None,
        event_id: Optional[str] = None,
        limit: int = 50,
    ) -> dict[str, Any]:
        total, items = self._store.list_emails(
            status=status,
            category=category,
            event_id=event_id,
            limit=limit,
        )
        return {"total": total, "items": items}

    def resend_email(self, email_id: int) -> dict[str, Any]:
        existing = self._store.get_email(email_id)
        if existing is None:
            raise NotFoundError(
                f"Email outbox entry '{email_id}' was not found.",
                {"email_id": email_id},
            )
        mode = get_email_mode()
        if mode == "smtp":
            self._store.update_email_delivery(
                email_id,
                status="queued",
                error_message=None,
                sent_at=None,
            )
            return self._deliver_smtp_sync(
                email_id,
                existing["recipient_email"],
                existing["subject"],
                existing["body"],
            )
        updated = self._store.update_email_delivery(
            email_id,
            status="outbox",
            error_message=None,
            sent_at=_utc_now_iso(),
        )
        assert updated is not None
        return updated
