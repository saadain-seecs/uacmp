import base64, hashlib, os, secrets
from datetime import datetime, timedelta, timezone
import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from .config import settings

_ph = PasswordHasher()  # Argon2id


def hash_password(pw: str) -> str:
    return _ph.hash(pw)


def verify_password(pw: str, hashed: str) -> bool:
    try:
        return _ph.verify(hashed, pw)
    except (VerifyMismatchError, InvalidHashError):
        return False


def sha256(s: str) -> str:
    return hashlib.sha256(s.encode()).hexdigest()


def new_gateway_key() -> tuple[str, str, str]:
    """Returns (raw key, display prefix, sha256 hash). The raw key is shown once and never stored."""
    raw = "uacmp_" + base64.urlsafe_b64encode(secrets.token_bytes(32)).decode().rstrip("=")
    return raw, raw[:10], sha256(raw)


def create_token(user_id: int, role: str, org_id: int, remember: bool = False) -> tuple[str, datetime]:
    hours = settings.jwt_hours * 90 if remember else settings.jwt_hours  # 'keep me signed in': 30 days instead of 8 hours
    exp = datetime.now(timezone.utc) + timedelta(hours=hours)
    tok = jwt.encode({"sub": str(user_id), "role": role, "org": org_id, "exp": exp}, settings.jwt_secret, algorithm="HS256")
    return tok, exp


def decode_token(token: str) -> dict:
    return jwt.decode(token, settings.jwt_secret, algorithms=["HS256"])


class KeyVault:
    """Encrypts provider API keys at rest with AES-256-GCM. The master key never touches the database."""

    def __init__(self, key: bytes):
        self._aes = AESGCM(key)

    def encrypt(self, plain: str) -> str:
        nonce = os.urandom(12)
        return base64.b64encode(nonce + self._aes.encrypt(nonce, plain.encode(), None)).decode()

    def decrypt(self, blob: str) -> str:
        raw = base64.b64decode(blob)
        return self._aes.decrypt(raw[:12], raw[12:], None).decode()

    @staticmethod
    def mask(plain: str) -> str:
        return ("\u2022" * 8) + plain[-4:] if len(plain) >= 8 else "\u2022" * 8


vault = KeyVault(settings.master_key)
