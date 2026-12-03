"""Add wahoo_connections table for Wahoo Cloud API OAuth integration.

Revision ID: a7b8c9d0e1f2
Revises: f1a2b3c4d5e6
Create Date: 2026-12-02 00:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "a7b8c9d0e1f2"
down_revision: str | None = "f1a2b3c4d5e6"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

_TABLE_NAME = "wahoo_connections"
_USER_ID_INDEX = "ix_wahoo_connections_user_id"


def upgrade() -> None:
    """Create the ``wahoo_connections`` table and its unique ``user_id`` index."""
    op.create_table(
        _TABLE_NAME,
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column(
            "user_id",
            sa.Uuid(),
            nullable=False,
            comment="User ID that owns this Wahoo connection",
        ),
        sa.Column(
            "client_id",
            sa.String(length=512),
            nullable=True,
            comment="Wahoo API client ID encrypted at rest with Fernet key",
        ),
        sa.Column(
            "client_secret",
            sa.String(length=512),
            nullable=True,
            comment="Wahoo API client secret encrypted at rest with Fernet key",
        ),
        sa.Column(
            "access_token",
            sa.String(length=1024),
            nullable=True,
            comment="Wahoo OAuth access token encrypted at rest with Fernet key",
        ),
        sa.Column(
            "refresh_token",
            sa.String(length=1024),
            nullable=True,
            comment="Wahoo OAuth refresh token encrypted at rest with Fernet key",
        ),
        sa.Column(
            "token_expires_at",
            sa.DateTime(timezone=True),
            nullable=True,
            comment="UTC timestamp when the Wahoo access token expires",
        ),
        sa.Column(
            "wahoo_user_id",
            sa.String(length=128),
            nullable=True,
            comment="Wahoo athlete identifier",
        ),
        sa.Column(
            "last_synced_at",
            sa.DateTime(timezone=True),
            nullable=True,
            comment="UTC timestamp of the last successful Wahoo activity sync",
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
            comment="When this Wahoo connection record was created",
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
            comment="When this Wahoo connection record was last updated",
        ),
        sa.Column(
            "version",
            sa.Integer(),
            server_default="1",
            nullable=False,
            comment="Optimistic-concurrency counter, surfaced to clients as the ETag",
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(_USER_ID_INDEX, _TABLE_NAME, ["user_id"], unique=True)


def downgrade() -> None:
    """Drop the ``wahoo_connections`` table and its index."""
    op.drop_index(_USER_ID_INDEX, table_name=_TABLE_NAME)
    op.drop_table(_TABLE_NAME)
