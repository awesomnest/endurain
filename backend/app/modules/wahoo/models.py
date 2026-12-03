"""SQLAlchemy ORM models for the Wahoo integration module."""

import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

from core.database import Base


class WahooConnection(Base):
    """Per-user Wahoo Cloud API application credentials and OAuth tokens.

    Attributes:
        id: Primary key, a random UUID.
        user_id: Unique foreign key to the owning user.
        client_id: Fernet-encrypted Wahoo API client ID.
        client_secret: Fernet-encrypted Wahoo API client secret.
        access_token: Fernet-encrypted Wahoo OAuth access token.
        refresh_token: Fernet-encrypted Wahoo OAuth refresh token (single-use).
        token_expires_at: UTC instant when the current access token expires.
        wahoo_user_id: Wahoo athlete identifier returned by ``GET /v1/user``.
        last_synced_at: UTC instant of the last successful workout window sync.
        created_at: UTC instant when this connection row was created.
        updated_at: UTC instant when this connection row was last updated.
        version: Optimistic-concurrency counter surfaced to clients as the ETag.
    """

    __tablename__ = "wahoo_connections"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
        comment="User ID that owns this Wahoo connection",
    )
    client_id: Mapped[str | None] = mapped_column(
        String(length=512),
        default=None,
        nullable=True,
        comment="Wahoo API client ID encrypted at rest with Fernet key",
    )
    client_secret: Mapped[str | None] = mapped_column(
        String(length=512),
        default=None,
        nullable=True,
        comment="Wahoo API client secret encrypted at rest with Fernet key",
    )
    access_token: Mapped[str | None] = mapped_column(
        String(length=1024),
        default=None,
        nullable=True,
        comment="Wahoo OAuth access token encrypted at rest with Fernet key",
    )
    refresh_token: Mapped[str | None] = mapped_column(
        String(length=1024),
        default=None,
        nullable=True,
        comment="Wahoo OAuth refresh token encrypted at rest with Fernet key",
    )
    token_expires_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        default=None,
        nullable=True,
        comment="UTC timestamp when the Wahoo access token expires",
    )
    wahoo_user_id: Mapped[str | None] = mapped_column(
        String(length=128),
        default=None,
        nullable=True,
        comment="Wahoo athlete identifier",
    )
    last_synced_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True),
        default=None,
        nullable=True,
        comment="UTC timestamp of the last successful Wahoo activity sync",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        comment="When this Wahoo connection record was created",
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
        comment="When this Wahoo connection record was last updated",
    )
    version: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=1,
        server_default="1",
        comment="Optimistic-concurrency counter, surfaced to clients as the ETag",
    )

    __mapper_args__ = {"version_id_col": version}  # noqa: RUF012
