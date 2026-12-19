"""Connectors for platforms whose API access is not granted. They report RESTRICTED, never operational."""
from packages.contracts.messaging import MessagingProvider
from .base import RestrictedConnector


class MessengerConnector(RestrictedConnector):
    provider = MessagingProvider.FACEBOOK_MESSENGER
    display_name = "Facebook Messenger"
    reason = "Messenger Platform needs a Facebook Page and Meta App Review for pages_messaging."
    requirements = ["Facebook Page", "Meta app with pages_messaging (App Review)", "Page access token"]


class InstagramConnector(RestrictedConnector):
    provider = MessagingProvider.INSTAGRAM_DM
    display_name = "Instagram Direct Messages"
    reason = "Instagram messaging API needs a professional account linked to a Page and Meta App Review."
    requirements = ["Instagram professional account", "instagram_manage_messages (App Review)"]


class XConnector(RestrictedConnector):
    provider = MessagingProvider.X_DM
    display_name = "X (Twitter) Direct Messages"
    reason = "X DM API requires a paid API tier with dm.read/dm.write scopes."
    requirements = ["X developer project on a paid tier", "OAuth2 user token with dm.read dm.write"]


class EcommerceWebConnector(RestrictedConnector):
    provider = MessagingProvider.ECOMMERCE_WEB
    display_name = "E-commerce website chat"
    reason = "Browser agent (Playwright) not implemented yet."
    requirements = ["Playwright browser agent", "Authorized test websites"]
