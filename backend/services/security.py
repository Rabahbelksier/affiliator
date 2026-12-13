"""Security utilities: credential encryption at rest, password hashing, and log redaction."""

from __future__ import annotations

import base64
import hashlib
import hmac
import logging
import os
import secrets
from typing import Optional

from cryptography.fernet import Fernet, InvalidToken

logger = logging.getLogger("backend.services.security")

ENCRYPTED_PREFIX = "enc::"


def _derive_fernet_key(raw_key: str) -> bytes:
    """Derive a valid 32-byte URL-safe base64 Fernet key from any secret string."""
    digest = hashlib.sha256(raw_key.encode("utf-8")).digest()
    return base64.urlsafe_b64encode(digest)


class CredentialCipher:
    """Encrypts/decrypts sensitive credentials stored in DB while tolerating plaintext Ali Affiliate rows."""

    def __init__(self, encryption_key: str) -> None:
        self._fernet: Optional[Fernet] = None
        if encryption_key:
            try:
                self._fernet = Fernet(_derive_fernet_key(encryption_key))
            except Exception as exc:
                logger.error("Invalid ENCRYPTION_KEY format: %s", exc)

    def encrypt(self, plaintext: Optional[str]) -> Optional[str]:
        if not plaintext:
            return plaintext
        if plaintext.startswith(ENCRYPTED_PREFIX):
            return plaintext
        if self._fernet is None:
            return plaintext
        token = self._fernet.encrypt(plaintext.encode("utf-8")).decode("ascii")
        return f"{ENCRYPTED_PREFIX}{token}"

    def decrypt(self, stored_value: Optional[str]) -> Optional[str]:
        if not stored_value:
            return stored_value
        if not stored_value.startswith(ENCRYPTED_PREFIX):
            # Backward compatibility with plaintext rows managed by Ali Affiliate
            return stored_value
        if self._fernet is None:
            logger.error("Cannot decrypt encrypted credential because ENCRYPTION_KEY is not set")
            return None
        raw_token = stored_value[len(ENCRYPTED_PREFIX):]
        try:
            return self._fernet.decrypt(raw_token.encode("ascii")).decode("utf-8")
        except InvalidToken:
            logger.error("Failed to decrypt credential: invalid encryption key or corrupted token")
            return None


def hash_password(password: str) -> str:
    """Securely hash a password using PBKDF2-HMAC-SHA256 with a random salt."""
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt.encode("utf-8"), 260_000)
    return f"pbkdf2_sha256$260000${salt}${dk.hex()}"


def verify_password(password: str, stored_hash: str) -> bool:
    """Verify a password against a PBKDF2 hash in constant time."""
    try:
        scheme, iterations_str, salt, expected_hex = stored_hash.split("$", 3)
        if scheme != "pbkdf2_sha256":
            return False
        dk = hashlib.pbkdf2_hmac(
            "sha256",
            password.encode("utf-8"),
            salt.encode("utf-8"),
            int(iterations_str),
        )
        return hmac.compare_digest(dk.hex(), expected_hex)
    except Exception:
        return False


def redact_secret(value: Optional[str]) -> str:
    """Return a safe redacted representation for logs."""
    if not value:
        return "<empty>"
    if len(value) <= 6:
        return "***"
    return f"{value[:3]}***{value[-2:]}"
