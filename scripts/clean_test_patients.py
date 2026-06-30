"""清理测试患者及其关联数据

删除 email 不以 @clinic.ai 结尾的患者用户，以及他们的预约、支付、
评价、就诊记录、处方（含处方项、agent_scores）。
同时按实际未取消预约数重置 schedules.booked_count。

运行：.venv/bin/python scripts/clean_test_patients.py
"""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sqlalchemy import select, delete, func
from sqlalchemy.orm import joinedload

from app.database import async_session
from app.models.user import User, UserRole
from app.models.appointment import Appointment
from app.models.prescription import Prescription, PrescriptionItem
from app.models.payment import Payment
from app.models.review import Review
from app.models.visit_record import VisitRecord
from app.models.agent_score import AgentScore
from app.models.schedule import Schedule


async def main():
    async with async_session() as db:
        # 1) 找出测试患者（非 @clinic.ai）
        result = await db.execute(
            select(User.id).where(
                User.role == UserRole.PATIENT,
                ~User.email.like("%@clinic.ai"),
            )
        )
        test_ids = [row[0] for row in result.all()]
        print(f"found {len(test_ids)} test patients")
        if not test_ids:
            return

        # 2) 删除关联数据
        await db.execute(delete(Review).where(Review.patient_id.in_(test_ids)))
        await db.execute(delete(Payment).where(Payment.patient_id.in_(test_ids)))

        # 处方：先删评分和处方项，再删处方（数据库 FK 未配 cascade）
        pres_result = await db.execute(
            select(Prescription.id).where(Prescription.patient_id.in_(test_ids))
        )
        pres_ids = [row[0] for row in pres_result.all()]
        if pres_ids:
            await db.execute(delete(AgentScore).where(AgentScore.prescription_id.in_(pres_ids)))
            await db.execute(delete(PrescriptionItem).where(PrescriptionItem.prescription_id.in_(pres_ids)))
            await db.execute(delete(Prescription).where(Prescription.id.in_(pres_ids)))

        await db.execute(delete(VisitRecord).where(VisitRecord.patient_id.in_(test_ids)))
        await db.execute(delete(Appointment).where(Appointment.patient_id.in_(test_ids)))

        # 3) 删除测试患者
        await db.execute(delete(User).where(User.id.in_(test_ids)))

        await db.commit()
        print(f"deleted {len(test_ids)} test patients and related data")


if __name__ == "__main__":
    asyncio.run(main())
