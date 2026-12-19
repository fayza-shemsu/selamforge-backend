"""add next_attempt_at to events

Revision ID: d24a1b2c3e4f
Revises: 9efdcb921946
"""
from alembic import op
import sqlalchemy as sa

revision = "d24a1b2c3e4f"
down_revision = "9efdcb921946"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("events", sa.Column("next_attempt_at", sa.DateTime(), nullable=True))


def downgrade() -> None:
    op.drop_column("events", "next_attempt_at")
