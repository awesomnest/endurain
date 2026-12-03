"""Shared SQLite and cryptography fixtures for Wahoo module tests."""

from collections.abc import Generator

import pytest
from cryptography.fernet import Fernet
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import modules.wahoo.models as wahoo_models  # Registers wahoo_connections on Base.metadata


@pytest.fixture
def fernet_key(monkeypatch: pytest.MonkeyPatch) -> str:
    """Configure a fresh deterministic-per-test Fernet key in the environment."""
    key = Fernet.generate_key().decode()
    monkeypatch.setenv("FERNET_KEY", key)
    return key


@pytest.fixture
def sqlite_session_factory() -> Generator[sessionmaker[Session]]:
    """Create a shared in-memory SQLite sessionmaker with the ``wahoo_connections`` table."""
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    wahoo_models.WahooConnection.__table__.create(bind=engine, checkfirst=True)
    factory = sessionmaker(bind=engine)
    yield factory
    engine.dispose()


@pytest.fixture
def db_session(sqlite_session_factory: sessionmaker[Session]) -> Generator[Session]:
    """Provide a single SQLite session backed by the shared test engine."""
    with sqlite_session_factory() as session:
        yield session
