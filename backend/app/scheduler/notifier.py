"""Multi-Platform Notification Dispatcher (Android PWA Web Push, Desktop Live Alert, Webhook & Email)."""

from __future__ import annotations

import asyncio
import json
import logging
import smtplib
from email.mime.text import MIMEText
from typing import Any, Dict, List
import httpx
from sqlalchemy.orm import Session

from app.config import settings
from app.models.push_subscription import PushSubscription
from app.websocket_manager import ws_manager

logger = logging.getLogger("seo_agent.notifier")


class MultiPlatformNotifier:
    """Delivers daily 09:00 AM summaries and critical ranking alerts to Desktop, Android PWA, and Email/Webhook."""

    @staticmethod
    def _send_single_webpush(sub: Dict[str, str], payload_json: str) -> bool:
        if not (settings.vapid_private_key.strip() and settings.vapid_public_key.strip()):
            return False
        try:
            from pywebpush import webpush

            webpush(
                subscription_info={
                    "endpoint": sub["endpoint"],
                    "keys": {"p256dh": sub["p256dh"], "auth": sub["auth"]},
                },
                data=payload_json,
                vapid_private_key=settings.vapid_private_key,
                vapid_claims={"sub": settings.vapid_claims_email},
            )
            return True
        except Exception as exc:
            logger.warning("WebPush delivery failed: %s", exc)
            return False

    @staticmethod
    def _send_smtp_summary(subject: str, body_text: str) -> bool:
        if not (settings.smtp_username.strip() and settings.smtp_password.strip()):
            return False
        try:
            msg = MIMEText(body_text, "plain", "utf-8")
            msg["Subject"] = subject
            msg["From"] = settings.smtp_username
            msg["To"] = settings.smtp_username

            with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=15) as server:
                server.starttls()
                server.login(settings.smtp_username, settings.smtp_password)
                server.sendmail(settings.smtp_username, [settings.smtp_username], msg.as_string())
            return True
        except Exception as exc:
            logger.warning("SMTP alert failed: %s", exc)
            return False

    async def dispatch_notification(
        self,
        db: Session,
        title: str,
        body: str,
        extra_data: Dict[str, Any] | None = None,
    ) -> Dict[str, Any]:
        envelope = {
            "title": title,
            "body": body,
            "data": extra_data or {},
        }

        # 1. Instant WebSocket push to Desktop PyWebView & Live Web/PWA Dashboards
        await ws_manager.broadcast_event("push_notification", envelope)
        await ws_manager.broadcast_log(
            module="notifier",
            level="INFO",
            message=f"Notification dispatched: {title} — {body}",
        )

        # 2. Android / Browser VAPID Web Push Subscriptions
        subs = db.query(PushSubscription).all()
        sub_dicts: List[Dict[str, str]] = [
            {"endpoint": s.endpoint, "p256dh": s.p256dh, "auth": s.auth} for s in subs
        ]
        payload_json = json.dumps(envelope, ensure_ascii=False)
        push_sent = 0
        for sd in sub_dicts:
            ok = await asyncio.to_thread(self._send_single_webpush, sd, payload_json)
            if ok:
                push_sent += 1

        # 3. Optional Webhook (Slack / Discord / Telegram bridge)
        webhook_sent = False
        if settings.alert_webhook_url.strip():
            try:
                async with httpx.AsyncClient(timeout=10.0) as client:
                    r = await client.post(
                        settings.alert_webhook_url.strip(),
                        json={"text": f"*{title}*\n{body}", **envelope},
                    )
                    webhook_sent = r.status_code < 400
            except Exception:
                webhook_sent = False

        # 4. Optional SMTP Email Summary
        email_sent = await asyncio.to_thread(self._send_smtp_summary, title, body)

        return {
            "websocket_broadcast": True,
            "android_pwa_push_sent": push_sent,
            "webhook_sent": webhook_sent,
            "email_sent": email_sent,
        }


notification_dispatcher = MultiPlatformNotifier()
