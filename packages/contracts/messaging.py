"""Official messaging API integration contracts (WhatsApp Cloud API & Telegram Bot API).

External connections remain disabled until authorized test credentials are configured.
"""

from datetime import datetime
from enum import Enum
from typing import Any, Optional
from pydantic import BaseModel, Field, field_validator


class MessagingProvider(str, Enum):
    WHATSAPP_CLOUD = "whatsapp_cloud"
    TELEGRAM_BOT = "telegram_bot"
    FACEBOOK_MESSENGER = "facebook_messenger"
    INSTAGRAM_DM = "instagram_dm"
    X_DM = "x_dm"
    ECOMMERCE_WEB = "ecommerce_web"


class DeliveryStatus(str, Enum):
    QUEUED = "queued"
    SENT = "sent"
    DELIVERED = "delivered"
    READ = "read"
    FAILED = "failed"
    BLOCKED_POLICY = "blocked_policy"
    DISABLED_STUB = "disabled_stub"


class InboundMessageEvent(BaseModel):
    """Normalized inbound webhook event from an official messaging API."""

    provider: MessagingProvider
    provider_event_id: str = Field(..., min_length=1, max_length=128)
    provider_message_id: str = Field(..., min_length=1, max_length=128)
    sender_external_id: str = Field(..., min_length=1, max_length=128)
    recipient_external_id: str = Field(..., min_length=1, max_length=128)
    user_initiated: bool = Field(
        ...,
        description="True only when the external user initiated contact (opens 24h CSW on WhatsApp / bot start on Telegram).",
    )
    body_text: str = Field(..., min_length=1, max_length=8192)
    occurred_at: datetime
    raw_payload: dict[str, Any] = Field(default_factory=dict)

    @field_validator("body_text")
    @classmethod
    def strip_and_require_text(cls, v: str) -> str:
        cleaned = v.strip()
        if not cleaned:
            raise ValueError("body_text must not be blank")
        return cleaned


class OutboundDispatchRequest(BaseModel):
    """Request to send an opt-in victim/complainant update via an official messaging API."""

    provider: MessagingProvider
    case_id: str
    conversation_id: str
    recipient_external_id: str = Field(..., min_length=1, max_length=128)
    message_category: str = Field(
        ...,
        description="e.g., 'bnss_193_status_update' or 'opt_in_reply'. 'bnss_35_notice' is strictly blocked.",
    )
    template_name: Optional[str] = Field(default=None, max_length=128)
    body_text: str = Field(..., min_length=1, max_length=4096)
    idempotency_key: str = Field(..., min_length=8, max_length=128)
    within_customer_service_window: bool = False


class MessagingErrorDetail(BaseModel):
    code: str
    message: str
    retryable: bool = False
    policy_blocked: bool = False


class OutboundDispatchResult(BaseModel):
    provider: MessagingProvider
    idempotency_key: str
    status: DeliveryStatus
    provider_message_id: Optional[str] = None
    live_transport_executed: bool = False
    error: Optional[MessagingErrorDetail] = None
    checked_at: datetime
