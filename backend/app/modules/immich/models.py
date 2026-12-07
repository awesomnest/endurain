"""SQLAlchemy ORM model for the Immich integration module."""

import uuid
from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, true
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import func

import modules.immich.constants as immich_constants
from core.database import Base


class ImmichConnection(Base):
    """Per-user self-hosted Immich server URL, encrypted API key, and lookup settings.

    Attributes:
        id: Primary key, a random UUID.
        user_id: Unique foreign key to the owning user.
        server_url: Normalized base URL of the user's Immich server (without trailing slash).
        api_key: Fernet-encrypted Immich API key.
        enabled: Whether automatic activity photo lookup is enabled.
        time_buffer_minutes: Padding in minutes added before and after an activity window.
        created_at: UTC instant when this connection row was created.
        updated_at: UTC instant when this connection row was last updated.
    """

    __tablename__ = "immich_connections"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
        comment="User ID that owns this Immich connection",
    )
    server_url: Mapped[str] = mapped_column(
        String(length=512),
        nullable=False,
        comment="Base URL of the self-hosted Immich server without trailing slash",
    )
    api_key: Mapped[str] = mapped_column(
        String(length=1024),
        nullable=False,
        comment="Immich API key encrypted at rest with Fernet key",
    )
    enabled: Mapped[bool] = mapped_column(
        Boolean,
        nullable=False,
        default=True,
        server_default=true(),
        comment="Whether automatic Immich photo lookup is enabled for this user",
    )
    time_buffer_minutes: Mapped[int] = mapped_column(
        Integer,
        nullable=False,
        default=immich_constants.DEFAULT_TIME_BUFFER_MINUTES,
        server_default=str(immich_constants.DEFAULT_TIME_BUFFER_MINUTES),
        comment="Minutes of padding before activity start and after activity end",
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        comment="When this Immich connection record was created",
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
        comment="When this Immich connection record was last updated",
    )
