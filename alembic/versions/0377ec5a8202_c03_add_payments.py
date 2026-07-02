"""c03_add_payments

Revision ID: 0377ec5a8202
Revises: ad5dc6c8d42a
Create Date: 2026-06-27 19:33:28.810103

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "0377ec5a8202"
down_revision: Union[str, Sequence[str], None] = "ad5dc6c8d42a"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "payments",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column(
            "appointment_id",
            sa.Integer(),
            sa.ForeignKey("appointments.id"),
            nullable=False,
        ),
        sa.Column(
            "patient_id", sa.Integer(), sa.ForeignKey("users.id"), nullable=False
        ),
        sa.Column(
            "type",
            sa.Enum("REGISTRATION", "MEDICINE", name="paymenttype"),
            nullable=False,
        ),
        sa.Column("amount", sa.Integer(), nullable=False),
        sa.Column(
            "status",
            sa.Enum("PENDING", "PAID", "FAILED", "REFUNDED", name="paymentstatus"),
            nullable=False,
            server_default="PENDING",
        ),
        sa.Column("trade_no", sa.String(64), unique=True),
        sa.Column("paid_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), server_default=sa.func.now()),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_payments_appointment", "payments", ["appointment_id"])
    op.create_index("ix_payments_trade_no", "payments", ["trade_no"])


def downgrade() -> None:
    op.drop_index("ix_payments_trade_no")
    op.drop_index("ix_payments_appointment")
    op.drop_table("payments")
    op.execute("DROP TYPE IF EXISTS paymentstatus")
    op.execute("DROP TYPE IF EXISTS paymenttype")
