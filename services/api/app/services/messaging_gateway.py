"""Official messaging integration service (disabled by default until authorized credentials exist)."""

from datetime import datetime, timezone
import sys
from pathlib import Path

CONTRACTS_PARENT = str(Path(__file__).resolve().parents[4])
if CONTRACTS_PARENT not in sys.path:
    sys.path.insert(0, CONTRACTS_PARENT)

from packages.contracts.messaging import (
    DeliveryStatus,
    MessagingErrorDetail,
    MessagingProvider,
    OutboundDispatchRequest,
    OutboundDispatchResult,
)
from app.core.config import Settings


def evaluate_outbound_dispatch(
    req: OutboundDispatchRequest,
    settings: Settings,
) -> OutboundDispatchResult:
    """Validate statutory & platform rules before any external transport.

    External connections remain disabled until authorized test credentials are configured.
    """
    now = datetime.now(timezone.utc)

    # Statutory guardrail: Satender Kumar Antil prohibits WhatsApp service of BNSS Sec 35 notices.
    if req.message_category.lower() in {"bnss_35_notice", "sec_35_notice", "appearance_notice"}:
        return OutboundDispatchResult(
            provider=req.provider,
            idempotency_key=req.idempotency_key,
            status=DeliveryStatus.BLOCKED_POLICY,
            live_transport_executed=False,
            error=MessagingErrorDetail(
                code="POLICY_BNSS_SEC35_BLOCKED",
                message="Automated WhatsApp/Telegram service of BNSS Section 35 appearance notices is prohibited (Satender Kumar Antil).",
                retryable=False,
                policy_blocked=True,
            ),
            checked_at=now,
        )

    if req.provider == MessagingProvider.WHATSAPP_CLOUD:
        if not req.within_customer_service_window and not req.template_name:
            return OutboundDispatchResult(
                provider=req.provider,
                idempotency_key=req.idempotency_key,
                status=DeliveryStatus.FAILED,
                live_transport_executed=False,
                error=MessagingErrorDetail(
                    code="131047",
                    message="WhatsApp 24-hour Customer Service Window closed and no Meta-approved utility template specified.",
                    retryable=False,
                    policy_blocked=True,
                ),
                checked_at=now,
            )
        if not settings.whatsapp_cloud_api_enabled or not settings.whatsapp_access_token:
            return OutboundDispatchResult(
                provider=req.provider,
                idempotency_key=req.idempotency_key,
                status=DeliveryStatus.DISABLED_STUB,
                live_transport_executed=False,
                error=MessagingErrorDetail(
                    code="INTEGRATION_DISABLED",
                    message="WhatsApp Cloud API is disabled until authorized test credentials are configured.",
                    retryable=False,
                    policy_blocked=False,
                ),
                checked_at=now,
            )

    if req.provider == MessagingProvider.TELEGRAM_BOT:
        if not req.within_customer_service_window:
            return OutboundDispatchResult(
                provider=req.provider,
                idempotency_key=req.idempotency_key,
                status=DeliveryStatus.BLOCKED_POLICY,
                live_transport_executed=False,
                error=MessagingErrorDetail(
                    code="TELEGRAM_BOT_CANNOT_INITIATE",
                    message="Forbidden: Telegram bots cannot initiate conversations until the user explicitly starts the bot.",
                    retryable=False,
                    policy_blocked=True,
                ),
                checked_at=now,
            )
        if not settings.telegram_bot_api_enabled or not settings.telegram_bot_token:
            return OutboundDispatchResult(
                provider=req.provider,
                idempotency_key=req.idempotency_key,
                status=DeliveryStatus.DISABLED_STUB,
                live_transport_executed=False,
                error=MessagingErrorDetail(
                    code="INTEGRATION_DISABLED",
                    message="Telegram Bot API is disabled until authorized test credentials are configured.",
                    retryable=False,
                    policy_blocked=False,
                ),
                checked_at=now,
            )

    # Live transport through the connector registry (only when enabled + credentials present).
    from app.connectors import get_connector

    connector = get_connector(req.provider)
    if connector is not None and connector.is_configured(settings):
        res = connector.send(settings, to=req.recipient_external_id, text=req.body_text,
                             template_name=req.template_name)
        if res.ok:
            return OutboundDispatchResult(
                provider=req.provider, idempotency_key=req.idempotency_key, status=DeliveryStatus.SENT,
                provider_message_id=res.provider_message_id, live_transport_executed=True, checked_at=now,
            )
        return OutboundDispatchResult(
            provider=req.provider, idempotency_key=req.idempotency_key, status=DeliveryStatus.FAILED,
            live_transport_executed=True, checked_at=now,
            error=MessagingErrorDetail(code=res.error_code or "SEND_FAILED", message=res.error_message or "",
                                       retryable=res.retryable, policy_blocked=False),
        )

    return OutboundDispatchResult(
        provider=req.provider,
        idempotency_key=req.idempotency_key,
        status=DeliveryStatus.DISABLED_STUB,
        live_transport_executed=False,
        error=MessagingErrorDetail(
            code="INTEGRATION_DISABLED",
            message="Connector not configured or restricted; see /integrations/status.",
            retryable=False,
            policy_blocked=False,
        ),
        checked_at=now,
    )
