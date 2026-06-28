"""c05_add_cancelled_status

Revision ID: c05
Revises: dd7d08fd1d65
Create Date: 2026-06-28

Add CANCELLED value to appointmentstatus enum. The Python model already
defines CANCELLED (AppointmentStatus.CANCELLED), but the init migration
did not include it. This migration patches the database enum to match.
"""

from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c05"
down_revision: Union[str, Sequence[str], None] = "dd7d08fd1d65"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.execute("ALTER TYPE appointmentstatus ADD VALUE IF NOT EXISTS 'CANCELLED'")


def downgrade() -> None:
    # PostgreSQL does not support removing enum values in general.
    # To roll back, the database must be recreated.
    pass
