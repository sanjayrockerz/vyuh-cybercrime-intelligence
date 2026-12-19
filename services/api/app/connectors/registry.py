from typing import Optional

from packages.contracts.messaging import MessagingProvider
from app.core.config import Settings
from .base import ConnectorStatus, MessagingConnector
from .restricted import EcommerceWebConnector, InstagramConnector, MessengerConnector, XConnector
from .telegram import TelegramBotConnector
from .whatsapp import WhatsAppCloudConnector

_REGISTRY: dict[MessagingProvider, MessagingConnector] = {
    c.provider: c for c in (
        WhatsAppCloudConnector(), TelegramBotConnector(), MessengerConnector(),
        InstagramConnector(), XConnector(), EcommerceWebConnector(),
    )
}


def get_connector(provider: MessagingProvider) -> Optional[MessagingConnector]:
    return _REGISTRY.get(provider)


def all_statuses(settings: Settings, probe: bool = False) -> list[ConnectorStatus]:
    return [(c.connect(settings) if probe else c.status(settings)) for c in _REGISTRY.values()]
