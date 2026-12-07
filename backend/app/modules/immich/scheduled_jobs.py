"""Scheduled startup task for re-encrypting Immich API keys after FERNET_KEY rotation."""

import core.database as core_database
import modules.immich.service as immich_service

REENCRYPT_LOCK_NAME = "immich_reencrypt"


def reencrypt_stored_secrets() -> None:
    """Re-encrypt Immich API keys under the first ``FERNET_KEY``; no-op when only one key is configured."""
    with core_database.SessionLocal() as db:
        immich_service.reencrypt_stored_secrets(db)
