"""add visit_records + prescription item type/extra

Revision ID: c01
Revises: bdb940939f03
Create Date: 2026-06-27
"""

from typing import Sequence, Union
import sqlalchemy as sa
from alembic import op

revision: str = "c01"
down_revision: Union[str, None] = "bdb940939f03"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # prescription_items: add type + extra
    op.add_column(
        "prescription_items",
        sa.Column("type", sa.String(20), nullable=False, server_default="drug"),
    )
    op.add_column(
        "prescription_items",
        sa.Column("extra", sa.JSON(), nullable=True),
    )

    # visit_records: new table
    op.create_table(
        "visit_records",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column(
            "appointment_id",
            sa.Integer(),
            sa.ForeignKey("appointments.id"),
            nullable=False,
            unique=True,
        ),
        sa.Column("doctor_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False),
        sa.Column(
            "patient_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False
        ),
        sa.Column("diagnosis", sa.String(500), nullable=True),
        sa.Column("chief_complaint", sa.String(500), nullable=True),
        sa.Column("physical_exam", sa.String(500), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_visit_records_appointment", "visit_records", ["appointment_id"])


def downgrade() -> None:
    op.drop_table("visit_records")
    op.drop_column("prescription_items", "extra")
    op.drop_column("prescription_items", "type")
