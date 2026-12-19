"""Telegram Bot API connector (official)."""
from __future__ import annotations

import hmac
from datetime import datetime, timezone
from typing import Any, Mapping, Optional

import httpx

from packages.contracts.messaging import InboundMessageEvent, MessagingProvider
from app.core.config import Settings
from .base import Capability, ConnectorState, ConnectorStatus, MessagingConnector, SendResult


class TelegramBotConnector(MessagingConnector):
    provider = MessagingProvider.TELEGRAM_BOT
    display_name = "Telegram Bot API"
    capabilities = {Capability.RECEIVE, Capability.SEND}

    def missing_requirements(self, s: Settings) -> list[str]:
        m = []
        if not s.telegram_bot_api_enabled: m.append("TELEGRAM_BOT_API_ENABLED=true")
        if not s.telegram_bot_token: m.append("TELEGRAM_BOT_TOKEN")
        if not s.telegram_webhook_secret: m.append("TELEGRAM_WEBHOOK_SECRET")
        return m

    def _url(self, s: Settings, method: str) -> str:
        return f"{s.telegram_api_base.rstrip('/')}/bot{s.telegram_bot_token}/{method}"

    def connect(self, s: Settings) -> ConnectorStatus:
        base = self.status(s)
        if base.state == ConnectorState.DISABLED:
            return base
        try:
            r = httpx.get(self._url(s, "getMe"), timeout=10)
            if r.status_code == 200 and r.json().get("ok"):
                base.state, base.live_verified = ConnectorState.CONNECTED, True
                base.detail = f"Connected as @{r.json()['result'].get('username')}."
            elif r.status_code in (401, 404):
                base.state, base.detail = ConnectorState.RESTRICTED, "Bot token rejected."
            else:
                base.state, base.detail = ConnectorState.ERROR, f"HTTP {r.status_code}"
        except httpx.HTTPError as e:
            base.state, base.detail = ConnectorState.ERROR, f"Network error: {e}"
        base.checked_at = datetime.now(timezone.utc)
        return base

    def register_webhook(self, s: Settings, public_url: str) -> bool:
        r = httpx.post(self._url(s, "setWebhook"),
                       json={"url": public_url, "secret_token": s.telegram_webhook_secret,
                             "allowed_updates": ["message"]}, timeout=10)
        return r.status_code == 200 and r.json().get("ok", False)

    def verify_request(self, headers: Mapping[str, str], raw_body: bytes, s: Settings) -> bool:
        if not s.telegram_webhook_secret:
            return False
        got = {k.lower(): v for k, v in headers.items()}.get("x-telegram-bot-api-secret-token", "")
        return hmac.compare_digest(got, s.telegram_webhook_secret)

    def parse_inbound(self, payload: dict[str, Any]) -> list[InboundMessageEvent]:
        m = payload.get("message")
        if not m or not (m.get("text") or "").strip() or m.get("chat", {}).get("type") != "private":
            return []
        chat = str(m["chat"]["id"])
        return [InboundMessageEvent(
            provider=self.provider,
            provider_event_id=str(payload.get("update_id")),
            provider_message_id=f"{chat}:{m['message_id']}",
            sender_external_id=chat,
            recipient_external_id="bot",
            user_initiated=True,
            body_text=m["text"].strip(),
            occurred_at=datetime.fromtimestamp(m["date"], tz=timezone.utc),
            raw_payload=m,
        )]

    def send(self, s: Settings, *, to: str, text: str, template_name: Optional[str] = None) -> SendResult:
        try:
            r = httpx.post(self._url(s, "sendMessage"), json={"chat_id": to, "text": text}, timeout=15)
        except httpx.HTTPError as e:
            return SendResult(False, error_code="NETWORK_ERROR", error_message=str(e), retryable=True)
        d = r.json() if r.headers.get("content-type", "").startswith("application/json") else {}
        if r.status_code == 200 and d.get("ok"):
            return SendResult(True, provider_message_id=f"{to}:{d['result']['message_id']}")
        return SendResult(False, error_code=str(d.get("error_code", r.status_code)),
                          error_message=d.get("description", r.text[:200]),
                          retryable=r.status_code >= 500 or r.status_code == 429)
