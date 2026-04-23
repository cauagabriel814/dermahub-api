"""add updated_at to all tables

Revision ID: 8c4e92f1a3d7
Revises: 1fc40b9c4e44
Create Date: 2026-04-18 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '8c4e92f1a3d7'
down_revision: Union[str, Sequence[str], None] = '1fc40b9c4e44'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


TABLES = [
    "clinics",
    "users",
    "patients",
    "procedure_types",
    "procedure_records",
    "message_templates",
    "automation_rules",
    "scheduled_messages",
    "message_logs",
    "patient_responses",
]


def upgrade() -> None:
    conn = op.get_bind()
    for table in TABLES:
        # Idempotent: only add if column does not exist
        exists = conn.execute(sa.text(
            "SELECT 1 FROM information_schema.columns "
            "WHERE table_schema = 'public' AND table_name = :t AND column_name = 'updated_at'"
        ), {"t": table}).scalar()
        if exists:
            continue
        op.add_column(
            table,
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        )
        op.execute(f"UPDATE {table} SET updated_at = created_at WHERE updated_at IS NULL")
        op.alter_column(table, "updated_at", nullable=False)


def downgrade() -> None:
    conn = op.get_bind()
    for table in TABLES:
        exists = conn.execute(sa.text(
            "SELECT 1 FROM information_schema.columns "
            "WHERE table_schema = 'public' AND table_name = :t AND column_name = 'updated_at'"
        ), {"t": table}).scalar()
        if exists:
            op.drop_column(table, "updated_at")
