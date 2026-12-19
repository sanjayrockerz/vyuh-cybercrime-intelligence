import hashlib, hmac, json
from app.connectors import all_statuses, get_connector
from app.core.config import Settings
from packages.contracts.messaging import MessagingProvider as P

S = Settings(whatsapp_cloud_api_enabled=True, whatsapp_phone_number_id="1", whatsapp_access_token="t",
             whatsapp_webhook_verify_token="v", whatsapp_app_secret="sec")
WA = {"entry": [{"id": "E", "changes": [{"value": {
    "metadata": {"display_phone_number": "9199", "phone_number_id": "1"},
    "messages": [{"id": "wamid.1", "from": "919876543210", "timestamp": "1760000000", "type": "text",
                  "text": {"body": "pay to abc@upi"}}],
    "statuses": [{"id": "wamid.9", "status": "failed", "errors": [{"code": 131047, "title": "window"}]}]}}]}]}


def test_signature_and_parse():
    c = get_connector(P.WHATSAPP_CLOUD); raw = json.dumps(WA).encode()
    good = "sha256=" + hmac.new(b"sec", raw, hashlib.sha256).hexdigest()
    assert c.verify_request({"X-Hub-Signature-256": good}, raw, S)
    assert not c.verify_request({"X-Hub-Signature-256": "sha256=bad"}, raw, S)
    assert not c.verify_request({"X-Hub-Signature-256": good}, raw, Settings())  # fails closed
    ev = c.parse_inbound(WA)[0]
    assert ev.sender_external_id == "919876543210" and ev.body_text == "pay to abc@upi"
    assert c.parse_delivery_updates(WA)[0].error_code == "131047"


def test_telegram_secret_and_parse():
    c = get_connector(P.TELEGRAM_BOT); s = Settings(telegram_webhook_secret="x")
    assert c.verify_request({"X-Telegram-Bot-Api-Secret-Token": "x"}, b"", s)
    assert not c.verify_request({}, b"", s)
    up = {"update_id": 5, "message": {"message_id": 2, "date": 1760000000, "text": "hi",
                                      "chat": {"id": 77, "type": "private"}}}
    assert c.parse_inbound(up)[0].provider_message_id == "77:2"


def test_status_never_falsely_operational():
    st = {s.provider: s for s in all_statuses(Settings())}
    assert st["whatsapp_cloud"].state.value == "disabled" and not st["whatsapp_cloud"].live_verified
    for k in ("facebook_messenger", "instagram_dm", "x_dm", "ecommerce_web"):
        assert st[k].state.value == "restricted"
    assert all_statuses(S)[0].state.value in {"pending_approval", "disabled"}  # configured != connected
