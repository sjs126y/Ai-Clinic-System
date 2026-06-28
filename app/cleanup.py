"""清理测试数据 — 保留种子数据，删除随机测试生成的数据

运行: uv run python -m app.cleanup
"""

from __future__ import annotations

import asyncio

from sqlalchemy import delete, select, text

from app.database import async_session
from app.models.appointment import Appointment
from app.models.doctor import Doctor
from app.models.payment import Payment
from app.models.prescription import Prescription
from app.models.review import Review
from app.models.schedule import Schedule
from app.models.user import User, UserRole
from app.models.visit_record import VisitRecord


async def cleanup():
    async with async_session() as db:
        print("Cleaning test data...")

        # 1. 删除所有支付记录
        result = await db.execute(delete(Payment))
        print(f"  Payments: {result.rowcount} deleted")

        # 2. 删除所有评价
        result = await db.execute(delete(Review))
        print(f"  Reviews: {result.rowcount} deleted")

        # 3. 删除所有就诊记录
        result = await db.execute(delete(VisitRecord))
        print(f"  Visit records: {result.rowcount} deleted")

        # 4. 先删 prescription_items（FK → prescriptions）
        from app.models.prescription import PrescriptionItem

        result = await db.execute(delete(PrescriptionItem))
        print(f"  Prescription items: {result.rowcount} deleted")

        # 5. 删除所有处方 + agent_scores
        from app.models.agent_score import AgentScore

        result = await db.execute(delete(AgentScore))
        print(f"  Agent scores: {result.rowcount} deleted")

        result = await db.execute(delete(Prescription))
        print(f"  Prescriptions: {result.rowcount} deleted")

        # 6. 删除所有预约
        result = await db.execute(delete(Appointment))
        print(f"  Appointments: {result.rowcount} deleted")

        # 6. 删除测试医生的排班（非种子医生的排班）
        test_doc_ids = (
            (
                await db.execute(
                    select(Doctor.id)
                    .join(User)
                    .where(User.name.regexp_match("^Dr[0-9]+"))
                )
            )
            .scalars()
            .all()
        )
        if test_doc_ids:
            result = await db.execute(
                delete(Schedule).where(Schedule.doctor_id.in_(test_doc_ids))
            )
            print(f"  Test doctor schedules: {result.rowcount} deleted")

        # 7. 删除测试医生
        if test_doc_ids:
            result = await db.execute(delete(Doctor).where(Doctor.id.in_(test_doc_ids)))
            print(f"  Test doctors: {result.rowcount} deleted")

        # 8. 删除测试医生对应的 User
        result = await db.execute(
            delete(User).where(
                User.role == UserRole.DOCTOR,
                User.name.regexp_match("^Dr[0-9]+"),
            )
        )
        print(f"  Test doctor users: {result.rowcount} deleted")

        # 9. 删除测试患者（保留 patient@clinic.ai 和 admin@ 和 agent@）
        result = await db.execute(
            delete(User).where(
                User.role == UserRole.PATIENT,
                User.email != "patient@clinic.ai",
            )
        )
        print(f"  Test patients: {result.rowcount} deleted")

        # 10. 清理种子医生多余的排班（保留未来14天）
        from datetime import date, timedelta

        today = date.today()
        cutoff = today + timedelta(days=14)
        result = await db.execute(delete(Schedule).where(Schedule.date > cutoff))
        print(f"  Stale schedules (>14d): {result.rowcount} deleted")

        # 11. 重置序列
        tables = [
            "payments",
            "reviews",
            "visit_records",
            "prescription_items",
            "prescriptions",
            "appointments",
        ]
        for t in tables:
            await db.execute(text(f"ALTER SEQUENCE {t}_id_seq RESTART WITH 1"))

        await db.commit()
        print(
            "\nCleanup complete. Run 'uv run python -m app.seed' to regenerate clean schedules."
        )


if __name__ == "__main__":
    asyncio.run(cleanup())
