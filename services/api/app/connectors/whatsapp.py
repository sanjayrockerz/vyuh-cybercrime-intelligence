"""WhatsApp Cloud API connector (official Meta Graph API)."""
from __future__ import annotations

import hashlib
import hmac
from datetime import datetime, timezone
from typing import Any, Mapping, Optional

import httpx

from packages.contracts.messaging import InboundMessageEvent, MessagingProvider
from app.core.config import Settings
from .base import (Capability, ConnectorState, ConnectorStatus, DeliveryUpdate,
                   MessagingConnector, SendResult)

GRAPH = "https://graph.facebook.com/v21.0"


class WhatsAppCloudConnector(MessagingConnector):
    provider = MessagingProvider.WHATSAPP_CLOUD
    display_name = "WhatsApp Cloud API"
    capabilities = {Capability.RECEIVE, Capability.SEND, Capability.DELIVERY_STATUS}

    def missing_requirements(self, s: Settings) -> list[str]:
        m = []
        if not s.whatsapp_cloud_api_enabled: m.append("WHATSAPP_CLOUD_API_ENABLED=true")
        if not s.whatsapp_phone_number_id: m.append("WHATSAPP_PHONE_NUMBER_ID")
        if not s.whatsapp_access_token: m.append("WHATSAPP_ACCESS_TOKEN")
        if not s.whatsapp_webhook_verify_token: m.append("WHATSAPP_WEBHOOK_VERIFY_TOKEN")
        if not s.whatsapp_app_secret: m.append("WHATSAPP_APP_SECRET (webhook signature validation)")
        return m

    def connect(self, s: Settings) -> ConnectorStatus:
        base = self.status(s)
        if base.state == ConnectorState.DISABLED:
            return base
        try:
            r = httpx.get(f"{GRAPH}/{s.whatsapp_phone_number_id}",
                          params={"fields": "display_phone_number,verified_name"},
                          headers={"Authorization": f"Bearer {s.whatsapp_access_token}"}, timeout=10)
            if r.status_code == 200:
                d = r.json()
                base.state, base.live_verified = ConnectorState.CONNECTED, True
                base.detail = f"Connected as {d.get('verified_name','?')} ({d.get('display_phone_number','?')})."
            elif r.status_code in (401, 403):
                base.state, base.detail = ConnectorState.RESTRICTED, f"Permission/token rejected (HTTP {r.status_code})."
            else:
                base.state, base.detail = ConnectorState.ERROR, f"Graph API HTTP {r.status_code}: {r.text[:200]}"
        except httpx.HTTPError as e:
            base.state, base.detail = ConnectorState.ERROR, f"Network error: {e}"
        base.checked_at = datetime.now(timezone.utc)
        return base

    # -- webhook handshake (GET) -------------------------------------
    @staticmethod
    def verify_subscription(mode: str, token: str, s: Settings) -> bool:
        return (mode == "subscribe" and bool(s.whatsapp_webhook_verify_token)
                and hmac.compare_digest(token or "", s.whatsapp_webhook_verify_token))

    # -- webhook delivery auth (POST) --------------------------------
    def verify_request(self, headers: Mapping[str, str], raw_body: bytes, s: Settings) -> bool:
        if not s.whatsapp_app_secret:
            return False  # fail closed
        sig = {k.lower(): v for k, v in headers.items()}.get("x-hub-signature-256", "")
        expected = "sha256=" + hmac.new(s.whatsapp_app_secret.encode(), raw_body, hashlib.sha256).hexdigest()
        return hmac.compare_digest(sig, expected)

    def parse_inbound(self, payload: dict[str, Any]) -> list[InboundMessageEvent]:
        out: list[InboundMessageEvent] = []
        for entry in payload.get("entry", []):
            for ch in entry.get("changes", []):
                v = ch.get("value", {})
                to_id = v.get("metadata", {}).get("display_phone_number") or v.get("metadata", {}).get("phone_number_id", "")
                for m in v.get("messages", []):
                    if m.get("type") != "text":
                        continue  # attachments: handled later; never silently drop text
                    body = (m.get("text", {}).get("body") or "").strip()
                    if not body or not to_id:
                        continue
                    out.append(InboundMessageEvent(
                        provider=self.provider,
                        provider_event_id=f"{entry.get('id','')}:{m['id']}"[:128],
                        provider_message_id=m["id"],
                        sender_external_id=m.get("from", ""),
                        recipient_external_id=to_id,
                        user_initiated=True,
                        body_text=body,
                        occurred_at=datetime.fromtimestamp(int(m.get("timestamp", 0)), tz=timezone.utc),
                        raw_payload=m,
                    ))
        return out

    def parse_delivery_updates(self, payload: dict[str, Any]) -> list[DeliveryUpdate]:
        ups = []
        for entry in payload.get("entry", []):
            for ch in entry.get("changes", []):
                for st in ch.get("value", {}).get("statuses", []):
                    err = (st.get("errors") or [{}])[0]
                    ups.append(DeliveryUpdate(st["id"], st.get("status", ""),
                                              str(err["code"]) if err.get("code") else None, err.get("title")))
        return ups

    def send(self, s: Settings, *, to: str, text: str, template_name: Optional[str] = None) -> SendResult:
        body: dict[str, Any] = {"messaging_product": "whatsapp", "to": to}
        if template_name:
            body.update(type="template", template={"name": template_name, "language": {"code": "en"}})
        else:
            body.update(type="text", text={"body": text, "preview_url": False})
        try:
            r = httpx.post(f"{GRAPH}/{s.whatsapp_phone_number_id}/messages", json=body,
                           headers={"Authorization": f"Bearer {s.whatsapp_access_token}"}, timeout=15)
        except httpx.HTTPError as e:
            return SendResult(False, error_code="NETWORK_ERROR", error_message=str(e), retryable=True)
        if r.status_code == 200:
            return SendResult(True, provider_message_id=r.json()["messages"][0]["id"])
        err = r.json().get("error", {}) if r.headers.get("content-type", "").startswith("application/json") else {}
        return SendResult(False, error_code=str(err.get("code", r.status_code)),
                          error_message=err.get("message", r.text[:200]),
                          retryable=r.status_code >= 500 or r.status_code == 429)
