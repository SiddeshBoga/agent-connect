"""Small stdlib-only password hash and signed admin session token helpers."""
import argparse
import base64
import hashlib
import hmac
import json
import secrets
import time
from app.core.config import settings

ALGORITHM = "pbkdf2_sha256"
ITERATIONS = 310_000
SESSION_SECONDS = 8 * 60 * 60

def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")

def _unb64(value: str) -> bytes:
    return base64.urlsafe_b64decode(value + "=" * (-len(value) % 4))

def hash_password(password: str, salt: bytes | None = None) -> str:
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode(), salt, ITERATIONS, dklen=32)
    return f"{ALGORITHM}:{ITERATIONS}:{base64.b64encode(salt).decode()}:{base64.b64encode(digest).decode()}"

def verify_password(password: str, encoded: str) -> bool:
    try:
        algorithm, iterations, salt_b64, digest_b64 = encoded.split(":", 3)
        if algorithm != ALGORITHM:
            return False
        expected = base64.b64decode(digest_b64, validate=True)
        candidate = hashlib.pbkdf2_hmac("sha256", password.encode(), base64.b64decode(salt_b64, validate=True), int(iterations), dklen=len(expected))
        return hmac.compare_digest(candidate, expected)
    except (ValueError, TypeError):
        return False

def create_admin_token(username: str) -> str:
    payload = _b64(json.dumps({"sub": username, "exp": int(time.time()) + SESSION_SECONDS}, separators=(",", ":")).encode())
    signature = _b64(hmac.new(settings.admin_signing_secret.encode(), payload.encode(), hashlib.sha256).digest())
    return f"{payload}.{signature}"

def verify_admin_token(token: str) -> bool:
    try:
        payload, signature = token.split(".", 1)
        expected = _b64(hmac.new(settings.admin_signing_secret.encode(), payload.encode(), hashlib.sha256).digest())
        if not hmac.compare_digest(signature, expected):
            return False
        claims = json.loads(_unb64(payload))
        return claims.get("sub") == settings.admin_username and int(claims.get("exp", 0)) > int(time.time())
    except (ValueError, TypeError, json.JSONDecodeError):
        return False

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Generate an AgentConnect ADMIN_PASSWORD_HASH")
    parser.add_argument("password")
    print(hash_password(parser.parse_args().password))
