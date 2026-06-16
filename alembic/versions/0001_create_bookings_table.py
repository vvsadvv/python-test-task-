"""Create bookings table."""

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0001_create_bookings_table"
down_revision: str | None = None
branch_labels: Sequence[str] | None = None
depends_on: Sequence[str] | None = None


def upgrade() -> None:
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        booking_status = postgresql.ENUM(
            "pending",
            "confirmed",
            "failed",
            name="booking_status",
        )
        booking_status.create(bind, checkfirst=True)
        status_type = postgresql.ENUM(
            "pending",
            "confirmed",
            "failed",
            name="booking_status",
            create_type=False,
        )
    else:
        status_type = sa.Enum(
            "pending",
            "confirmed",
            "failed",
            name="booking_status",
        )

    op.create_table(
        "bookings",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("scheduled_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("service_type", sa.String(length=100), nullable=False),
        sa.Column("status", status_type, nullable=False),
        sa.Column("task_id", sa.String(length=50), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("processed_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("task_id"),
    )
    op.create_index("ix_bookings_created_at", "bookings", ["created_at"], unique=False)
    op.create_index("ix_bookings_status", "bookings", ["status"], unique=False)


def downgrade() -> None:
    bind = op.get_bind()
    op.drop_index("ix_bookings_status", table_name="bookings")
    op.drop_index("ix_bookings_created_at", table_name="bookings")
    op.drop_table("bookings")
    if bind.dialect.name == "postgresql":
        postgresql.ENUM(
            "pending",
            "confirmed",
            "failed",
            name="booking_status",
        ).drop(bind, checkfirst=True)
