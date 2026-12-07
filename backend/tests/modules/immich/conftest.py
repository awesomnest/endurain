"""Shared SQLite, cryptography, and signing fixtures for Immich module tests."""

from collections.abc import Generator

import pytest
from cryptography.fernet import Fernet
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import core.signing as core_signing
import modules.immich.models as immich_models


@pytest.fixture
def fernet_key(monkeypatch: pytest.MonkeyPatch) -> str:
    """Configure a fresh deterministic-per-test Fernet key in the environment."""
    key = Fernet.generate_key().decode()
    monkeypatch.setenv("FERNET_KEY", key)
    return key


@pytest.fixture
def signing_secret(monkeypatch: pytest.MonkeyPatch) -> str:
    """Configure a deterministic SECRET_KEY for capability URL signing and clear the signer cache."""
    secret = "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef"
    monkeypatch.setenv("SECRET_KEY", secret)
    core_signing._serializer.cache_clear()
    yield secret
    core_signing._serializer.cache_clear()


@pytest.fixture
def sqlite_session_factory() -> Generator[sessionmaker[Session]]:
    """Create a shared in-memory SQLite sessionmaker with the ``immich_connections`` table."""
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    immich_models.ImmichConnection.__table__.create(bind=engine, checkfirst=True)
    factory = sessionmaker(bind=engine)
    yield factory
    engine.dispose()


@pytest.fixture
def db_session(sqlite_session_factory: sessionmaker[Session]) -> Generator[Session]:
    """Provide a single SQLite session backed by the shared test engine."""
    with sqlite_session_factory() as session:
        yield session
