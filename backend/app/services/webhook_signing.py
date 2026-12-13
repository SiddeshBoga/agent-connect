import hashlib
import hmac
import time
from app.core.config import settings

def webhook_signature(timestamp: str, body: bytes) -> str:
    digest = hmac.new(settings.webhook_secret.encode(), timestamp.encode() + b"." + body, hashlib.sha256).hexdigest()
    return f"sha256={digest}"

def verify_webhook_signature(timestamp: str, body: bytes, signature: str, now: int | None = None) -> bool:
    try:
        seconds = int(timestamp)
    except (TypeError, ValueError):
        return False
    if abs((int(time.time()) if now is None else now) - seconds) > 300:
        return False
    return hmac.compare_digest(webhook_signature(timestamp, body), signature)
