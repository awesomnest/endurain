"""Add immich_connections table for automatic zero-duplication Immich photo integration.

Revision ID: b8c9d0e1f2a3
Revises: a7b8c9d0e1f2
Create Date: 2026-12-07 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b8c9d0e1f2a3"
down_revision: str | None = "a7b8c9d0e1f2"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLE_NAME = "immich_connections"
_USER_ID_INDEX = "ix_immich_connections_user_id"


def upgrade() -> None:
    """Create the ``immich_connections`` table and its unique ``user_id`` index."""
    op.create_table(
        _TABLE_NAME,
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "user_id",
            sa.Uuid(),
            nullable=False,
            comment="User ID that owns this Immich connection",
        ),
        sa.Column(
            "server_url",
            sa.String(length=512),
            nullable=False,
            comment="Base URL of the self-hosted Immich server without trailing slash",
        ),
        sa.Column(
            "api_key",
            sa.String(length=1024),
            nullable=False,
            comment="Immich API key encrypted at rest with Fernet key",
        ),
        sa.Column(
            "enabled",
            sa.Boolean(),
            server_default=sa.true(),
            nullable=False,
            comment="Whether automatic Immich photo lookup is enabled for this user",
        ),
        sa.Column(
            "time_buffer_minutes",
            sa.Integer(),
            server_default="5",
            nullable=False,
            comment="Minutes of padding before activity start and after activity end",
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
            comment="When this Immich connection record was created",
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
            comment="When this Immich connection record was last updated",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(_USER_ID_INDEX, _TABLE_NAME, ["user_id"], unique=True)


def downgrade() -> None:
    """Drop the ``immich_connections`` table and its index."""
    op.drop_index(_USER_ID_INDEX, table_name=_TABLE_NAME)
    op.drop_table(_TABLE_NAME)
