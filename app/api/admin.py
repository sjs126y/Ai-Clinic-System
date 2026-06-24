from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.auth import require_role
from app.database import get_db
from app.models.user import User, UserRole
from app.models.doctor import Doctor
from app.models.department import Department
from app.models.schedule import Schedule
from app.models.appointment import Appointment, AppointmentStatus
from app.models.prescription import ReviewOutcome

router = APIRouter(prefix="/api/admin", tags=["管理端"])


@router.get("/stats")
async def get_stats(
    user: User = Depends(require_role(UserRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    """系统统计"""
    from sqlalchemy import func

    patient_count = (
        await db.execute(
            select(func.count()).select_from(User).where(User.role == UserRole.PATIENT)
        )
    ).scalar()
    doctor_count = (await db.execute(select(func.count()).select_from(Doctor))).scalar()
    dept_count = (
        await db.execute(select(func.count()).select_from(Department))
    ).scalar()
    appt_count = (
        await db.execute(select(func.count()).select_from(Appointment))
    ).scalar()

    return {
        "patients": patient_count,
        "doctors": doctor_count,
        "departments": dept_count,
        "appointments": appt_count,
    }


# ─── 科室管理 ───


@router.post("/departments", status_code=201)
async def create_department(
    name: str,
    description: str | None = None,
    user: User = Depends(require_role(UserRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    dept = Department(name=name, description=description)
    db.add(dept)
    await db.commit()
    await db.refresh(dept)
    return dept


@router.put("/departments/{dept_id}")
async def update_department(
    dept_id: int,
    name: str | None = None,
    description: str | None = None,
    user: User = Depends(require_role(UserRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Department).where(Department.id == dept_id))
    dept = result.scalar_one_or_none()
    if not dept:
        raise HTTPException(status_code=404, detail="科室不存在")
    if name:
        dept.name = name
    if description is not None:
        dept.description = description
    await db.commit()
    return dept


# ─── 医生管理 ───


@router.post("/doctors", status_code=201)
async def add_doctor(
    email: str,
    name: str,
    department_id: int,
    title: str,
    specialty: str | None = None,
    user: User = Depends(require_role(UserRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    """管理员添加医生（创建 User + Doctor）"""
    from app.auth import hash_password

    # 创建 User
    new_user = User(
        email=email,
        password_hash=hash_password("123456"),  # 默认密码，首次登录修改
        role=UserRole.DOCTOR,
        name=name,
    )
    db.add(new_user)
    await db.flush()

    doctor = Doctor(
        user_id=new_user.id,
        department_id=department_id,
        title=title,
        specialty=specialty,
    )
    db.add(doctor)
    await db.commit()
    await db.refresh(doctor)
    return doctor


# ─── 排班管理 ───


@router.post("/schedules", status_code=201)
async def create_schedule(
    doctor_id: int,
    date: str,
    period: str,
    max_patients: int = 20,
    user: User = Depends(require_role(UserRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    sched = Schedule(
        doctor_id=doctor_id,
        date=date,
        period=period.upper(),
        max_patients=max_patients,
        booked_count=0,
    )
    db.add(sched)
    await db.commit()
    await db.refresh(sched)
    return sched


# ─── 处方升级处理 ───


@router.get("/escalations")
async def list_escalations(
    user: User = Depends(require_role(UserRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    """查看所有被驳回 3 次的处方"""

    result = await db.execute(
        select(Appointment)
        .options(joinedload(Appointment.prescription))
        .where(Appointment.block_count >= 3)
        .order_by(Appointment.created_at.desc())
    )
    return result.scalars().all()


@router.post("/escalations/{appointment_id}/resolve")
async def resolve_escalation(
    appointment_id: int,
    decision: str,  # "approve" or "reject"
    user: User = Depends(require_role(UserRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    """管理员裁决升级处方"""
    result = await db.execute(
        select(Appointment).where(Appointment.id == appointment_id)
    )
    appt = result.scalar_one_or_none()
    if not appt:
        raise HTTPException(status_code=404, detail="预约不存在")
    if appt.block_count < 3:
        raise HTTPException(status_code=400, detail="该处方未达到升级条件")

    if decision == "approve":
        appt.status = AppointmentStatus.DISPENSING
        if appt.prescription:
            appt.prescription.review_outcome = ReviewOutcome.NORMAL
        appt.block_count = 0
    elif decision == "reject":
        # 医生可再次重开
        appt.status = AppointmentStatus.IN_CONSULTATION
        appt.block_count = 0
    else:
        raise HTTPException(status_code=400, detail="decision 必须是 approve 或 reject")

    await db.commit()
    return {"status": "ok", "decision": decision}
