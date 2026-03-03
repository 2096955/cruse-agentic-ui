"""Encryption utilities for BYOK API key storage.

Uses MultiFernet for key rotation support.
Issue #73: Allow users to provide their own LLM API key.
"""

import logging
import os

logger = logging.getLogger(__name__)

_fernet = None


def _get_fernet():
    """Get or create the MultiFernet instance.

    Uses CRUSE_FERNET_KEY environment variable. Supports multiple keys
    separated by commas for rotation (newest first).
    """
    global _fernet
    if _fernet is not None:
        return _fernet

    try:
        from cryptography.fernet import Fernet, MultiFernet
    except ImportError:
        logger.error("cryptography package not installed. Run: pip install cryptography")
        raise

    key_str = os.environ.get("CRUSE_FERNET_KEY")
    if not key_str:
        is_production = os.environ.get("CRUSE_ENV", "").lower() == "production"
        if is_production:
            raise RuntimeError(
                "CRUSE_FERNET_KEY must be set in production. "
                "Generate one with: python -c 'from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())'"
            )
        # Generate an ephemeral key for development (NOT persisted across restarts)
        logger.error(
            "CRUSE_FERNET_KEY not set! Generating ephemeral key. "
            "Any encrypted data will be LOST on restart. Set CRUSE_FERNET_KEY for persistence."
        )
        key_str = Fernet.generate_key().decode()
        os.environ["CRUSE_FERNET_KEY"] = key_str

    # Support multiple keys for rotation (comma-separated, newest first)
    keys = [k.strip() for k in key_str.split(",") if k.strip()]
    fernets = [Fernet(k.encode() if isinstance(k, str) else k) for k in keys]
    _fernet = MultiFernet(fernets)

    return _fernet


def encrypt_key(plaintext: str) -> str:
    """Encrypt an API key for storage.

    :param plaintext: The API key to encrypt.
    :return: The encrypted key as a string.
    """
    f = _get_fernet()
    return f.encrypt(plaintext.encode()).decode()


def decrypt_key(ciphertext: str) -> str:
    """Decrypt a stored API key.

    :param ciphertext: The encrypted key string.
    :return: The decrypted API key.
    """
    f = _get_fernet()
    return f.decrypt(ciphertext.encode()).decode()
