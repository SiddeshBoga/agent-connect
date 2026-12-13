from app.security.admin_auth import hash_password, verify_password, create_admin_token, verify_admin_token
from app.services.webhook_signing import webhook_signature, verify_webhook_signature
from app.core.config import settings

def test_password_hash_round_trip():
    stored = hash_password("a-long-test-password", b"fixed-test-salt")
    assert verify_password("a-long-test-password", stored)
    assert not verify_password("wrong-password", stored)

def test_admin_token_signature_and_expiry_shape():
    token = create_admin_token(settings.admin_username)
    assert verify_admin_token(token)
    assert not verify_admin_token(token + "tampered")

def test_webhook_signature_and_timestamp_window():
    body = b'{"type":"notification.created"}'
    timestamp = "1700000000"
    signature = webhook_signature(timestamp, body)
    assert verify_webhook_signature(timestamp, body, signature, now=1700000000)
    assert not verify_webhook_signature(timestamp, body, signature, now=1700000400)
    assert not verify_webhook_signature(timestamp, body + b" ", signature, now=1700000000)
