"""Tests for encryption module."""
import os
import pytest
from apps.cruse.backend.encryption import encrypt_key, decrypt_key, validate_encryption_config, reset_fernet, get_key_version


class TestEncryption:
    def setup_method(self):
        reset_fernet()
        # Set a test key
        from cryptography.fernet import Fernet
        self.test_key = Fernet.generate_key().decode()
        os.environ["CRUSE_FERNET_KEY"] = self.test_key

    def teardown_method(self):
        reset_fernet()
        os.environ.pop("CRUSE_FERNET_KEY", None)

    def test_encrypt_decrypt_roundtrip(self):
        plaintext = "sk-test-12345"
        encrypted = encrypt_key(plaintext)
        assert encrypted != plaintext
        decrypted = decrypt_key(encrypted)
        assert decrypted == plaintext

    def test_validate_encryption_config_succeeds(self):
        validate_encryption_config()  # Should not raise

    def test_validate_encryption_config_fails_in_production(self):
        reset_fernet()
        os.environ.pop("CRUSE_FERNET_KEY", None)
        os.environ["CRUSE_ENV"] = "production"
        try:
            with pytest.raises(RuntimeError, match="CRUSE_FERNET_KEY"):
                validate_encryption_config()
        finally:
            os.environ.pop("CRUSE_ENV", None)

    def test_key_version_single_key(self):
        assert get_key_version() == 1

    def test_key_version_multiple_keys(self):
        reset_fernet()
        from cryptography.fernet import Fernet
        key2 = Fernet.generate_key().decode()
        os.environ["CRUSE_FERNET_KEY"] = f"{key2},{self.test_key}"
        assert get_key_version() == 2

    def test_key_rotation_decrypt_with_old_key(self):
        # Encrypt with current key
        encrypted = encrypt_key("my-secret")
        # Add a new key (rotation)
        reset_fernet()
        from cryptography.fernet import Fernet
        new_key = Fernet.generate_key().decode()
        os.environ["CRUSE_FERNET_KEY"] = f"{new_key},{self.test_key}"
        # Should still decrypt with old key via MultiFernet
        decrypted = decrypt_key(encrypted)
        assert decrypted == "my-secret"
