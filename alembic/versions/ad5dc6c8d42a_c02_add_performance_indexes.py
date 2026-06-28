"""c02_add_performance_indexes

Revision ID: ad5dc6c8d42a
Revises: c01
Create Date: 2026-06-27 19:22:37.615337

"""

from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "ad5dc6c8d42a"
down_revision: Union[str, Sequence[str], None] = "c01"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 医生 Dashboard: WHERE status + ORDER BY created_at
    op.create_index(
        "ix_appointments_status_date", "appointments", ["status", "scheduled_date"]
    )
    # 患者预约列表: WHERE patient_id + ORDER BY created_at
    op.create_index(
        "ix_appointments_patient_status", "appointments", ["patient_id", "status"]
    )
    # 排班查询: WHERE doctor_id + date range
    op.create_index("ix_schedules_doctor_date", "schedules", ["doctor_id", "date"])
    # 药品搜索: ILIKE '%keyword%' 必须 text_pattern_ops
    op.create_index(
        "ix_medicines_name_trgm",
        "medicines",
        ["name"],
        postgresql_ops={"name": "text_pattern_ops"},
    )


def downgrade() -> None:
    op.drop_index("ix_medicines_name_trgm")
    op.drop_index("ix_schedules_doctor_date")
    op.drop_index("ix_appointments_patient_status")
    op.drop_index("ix_appointments_status_date")
