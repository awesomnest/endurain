"""Scheduled startup task for re-encrypting Wahoo secrets after FERNET_KEY rotation."""

import core.database as core_database
import modules.wahoo.service as wahoo_service

REENCRYPT_LOCK_NAME = "wahoo_reencrypt"


def reencrypt_stored_secrets() -> None:
    """Re-encrypt Wahoo secrets under the first ``FERNET_KEY``; no-op when only one key is configured."""
    with core_database.SessionLocal() as db:
        wahoo_service.reencrypt_stored_secrets(db)
