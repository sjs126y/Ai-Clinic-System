"""c04_add_medicine_price

Revision ID: dd7d08fd1d65
Revises: 0377ec5a8202
Create Date: 2026-06-27 21:09:05.439430

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "dd7d08fd1d65"
down_revision: Union[str, Sequence[str], None] = "0377ec5a8202"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "medicines",
        sa.Column("price", sa.Integer(), nullable=False, server_default="0"),
    )
    # Set default prices based on category
    op.execute("UPDATE medicines SET price = 2000 WHERE category = '检查项目'")
    op.execute("UPDATE medicines SET price = 1500 WHERE category = '治疗项目'")
    op.execute("UPDATE medicines SET price = 500 WHERE category = '转诊科室'")
    # Drugs: random between 500 and 3000 cents based on id
    op.execute(
        "UPDATE medicines SET price = 500 + (id * 13 % 2501) WHERE category NOT IN ('检查项目', '治疗项目', '转诊科室')"
    )


def downgrade() -> None:
    op.drop_column("medicines", "price")
