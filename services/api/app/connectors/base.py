"""Common connector interface. AI/intelligence modules depend only on this, never on platform APIs."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Mapping, Optional

from packages.contracts.messaging import InboundMessageEvent, MessagingProvider
from app.core.config import Settings


class ConnectorState(str, Enum):
    CONNECTED = "connected"
    RESTRICTED = "restricted"            # platform permission / API access missing
    PENDING_APPROVAL = "pending_approval"  # credentials configured, awaiting platform review/probe
    ERROR = "error"
    DISABLED = "disabled"                # feature flag off / credentials missing


class Capability(str, Enum):
    RECEIVE = "receive"
    SEND = "send"
    HISTORY = "history"
    ATTACHMENTS = "attachments"
    DELIVERY_STATUS = "delivery_status"
    INITIATE = "initiate"


@dataclass
class ConnectorStatus:
    provider: str
    display_name: str
    state: ConnectorState
    detail: str
    capabilities: list[str] = field(default_factory=list)       # what the code implements
    missing_requirements: list[str] = field(default_factory=list)
    live_verified: bool = False   # True only after a successful live probe
    checked_at: datetime = field(default_factory=lambda: datetime.now(timezone.utc))


@dataclass
class SendResult:
    ok: bool
    provider_message_id: Optional[str] = None
    error_code: Optional[str] = None
    error_message: Optional[str] = None
    retryable: bool = False


@dataclass
class DeliveryUpdate:
    provider_message_id: str
    status: str                      # sent | delivered | read | failed
    error_code: Optional[str] = None
    error_message: Optional[str] = None


class MessagingConnector(ABC):
    provider: MessagingProvider
    display_name: str
    capabilities: set[Capability] = set()

    # --- configuration -------------------------------------------------
    @abstractmethod
    def missing_requirements(self, settings: Settings) -> list[str]:
        """Human-readable list of what is still needed (empty == configured)."""

    def is_configured(self, settings: Settings) -> bool:
        return not self.missing_requirements(settings)

    # --- account connection / status ----------------------------------
    @abstractmethod
    def connect(self, settings: Settings) -> ConnectorStatus:
        """Live probe of the authorized account. Never marks CONNECTED without a successful call."""

    def status(self, settings: Settings) -> ConnectorStatus:
        """Cheap, offline status (no network)."""
        missing = self.missing_requirements(settings)
        if missing:
            return ConnectorStatus(self.provider.value, self.display_name, ConnectorState.DISABLED,
                                   "Not configured.", sorted(c.value for c in self.capabilities), missing)
        return ConnectorStatus(self.provider.value, self.display_name, ConnectorState.PENDING_APPROVAL,
                               "Configured; run connect probe to verify live access.",
                               sorted(c.value for c in self.capabilities))

    # --- inbound -------------------------------------------------------
    @abstractmethod
    def verify_request(self, headers: Mapping[str, str], raw_body: bytes, settings: Settings) -> bool:
        """Authenticate a webhook delivery (signature / secret token)."""

    @abstractmethod
    def parse_inbound(self, payload: dict[str, Any]) -> list[InboundMessageEvent]: ...

    def parse_delivery_updates(self, payload: dict[str, Any]) -> list[DeliveryUpdate]:
        return []

    # --- outbound ------------------------------------------------------
    @abstractmethod
    def send(self, settings: Settings, *, to: str, text: str,
             template_name: Optional[str] = None) -> SendResult: ...

    # --- optional ------------------------------------------------------
    def fetch_history(self, settings: Settings, thread_id: str) -> list[dict[str, Any]]:
        raise NotImplementedError(f"{self.display_name}: history retrieval not supported by the official API.")


class RestrictedConnector(MessagingConnector):
    """Implemented connector shell for platforms without granted API access.

    Reports RESTRICTED and never claims to be operational (problem statement D.10).
    """
    reason: str = ""
    requirements: list[str] = []

    def missing_requirements(self, settings: Settings) -> list[str]:
        return list(self.requirements)

    def connect(self, settings: Settings) -> ConnectorStatus:
        return self.status(settings)

    def status(self, settings: Settings) -> ConnectorStatus:
        return ConnectorStatus(self.provider.value, self.display_name, ConnectorState.RESTRICTED,
                               self.reason, [], list(self.requirements))

    def verify_request(self, headers, raw_body, settings) -> bool:
        return False

    def parse_inbound(self, payload):
        return []

    def send(self, settings, *, to, text, template_name=None) -> SendResult:
        return SendResult(False, error_code="INTEGRATION_RESTRICTED", error_message=self.reason)
