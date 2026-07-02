from __future__ import annotations


from datetime import date

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.auth import require_role
from app.database import get_db
from app.models.user import User, UserRole
from app.models.doctor import Doctor
from app.models.appointment import Appointment, AppointmentStatus
from app.models.prescription import Prescription, PrescriptionItem
from app.schemas.appointment import AppointmentDetailOut
from app.models.visit_record import VisitRecord
from app.schemas.prescription import (
    CreatePrescriptionRequest,
    PrescriptionOut,
)

router = APIRouter(
    prefix="/api/doctor",
    tags=["医生端"],
    responses={401: {"description": "未登录或 token 过期"}},
)

# ─── 看诊 ───


@router.get("/appointments", response_model=list[AppointmentDetailOut])
async def list_today_appointments(
    user: User = Depends(require_role(UserRole.DOCTOR)),
    db: AsyncSession = Depends(get_db),
):
    doctor_result = await db.execute(select(Doctor).where(Doctor.user_id == user.id))
    doctor = doctor_result.scalar_one_or_none()
    if not doctor:
        raise HTTPException(status_code=404, detail="医生信息不存在")

    result = await db.execute(
        select(Appointment)
        .options(
            joinedload(Appointment.patient),
            joinedload(Appointment.doctor).joinedload(Doctor.user),
            joinedload(Appointment.department),
            joinedload(Appointment.prescription).joinedload(Prescription.items),
            joinedload(Appointment.visit_record),
        )
        .where(Appointment.doctor_id == doctor.id)
        .order_by(Appointment.scheduled_date, Appointment.period)
    )
    return result.unique().scalars().all()


@router.get("/appointments/{appointment_id}")
async def get_appointment(
    appointment_id: int,
    user: User = Depends(require_role(UserRole.DOCTOR)),
    db: AsyncSession = Depends(get_db),
):
    """获取单个预约详情（含处方和就诊记录）"""
    result = await db.execute(
        select(Appointment)
        .options(
            joinedload(Appointment.prescription).joinedload(Prescription.items),
            joinedload(Appointment.patient),
            joinedload(Appointment.department),
            joinedload(Appointment.visit_record),
        )
        .where(Appointment.id == appointment_id)
    )
    appt = result.unique().scalar_one_or_none()
    if not appt:
        raise HTTPException(status_code=404, detail="预约不存在")
    doctor_result = await db.execute(select(Doctor).where(Doctor.user_id == user.id))
    doctor = doctor_result.scalar_one_or_none()
    if not doctor or appt.doctor_id != doctor.id:
        raise HTTPException(status_code=403, detail="非本人患者")

    from app.models.visit_record import VisitRecord
    from app.schemas.appointment import AppointmentDetailOut

    data = AppointmentDetailOut.model_validate(appt).model_dump()
    visit = (
        await db.execute(
            select(VisitRecord).where(VisitRecord.appointment_id == appt.id)
        )
    ).scalar_one_or_none()
    if visit:
        data["visit_record"] = {
            "id": visit.id,
            "diagnosis": visit.diagnosis or "",
            "chief_complaint": visit.chief_complaint or "",
            "physical_exam": visit.physical_exam or "",
            "notes": visit.notes or "",
        }
    return data


@router.patch("/appointments/{appointment_id}/start-consultation")
async def start_consultation(
    appointment_id: int,
    user: User = Depends(require_role(UserRole.DOCTOR)),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Appointment).where(Appointment.id == appointment_id)
    )
    appt = result.scalar_one_or_none()
    if not appt:
        raise HTTPException(status_code=404, detail="预约不存在")

    doctor_result = await db.execute(select(Doctor).where(Doctor.user_id == user.id))
    doctor = doctor_result.scalar_one_or_none()
    if not doctor or appt.doctor_id != doctor.id:
        raise HTTPException(status_code=403, detail="非本人患者")

    if not appt.can_transition_to(AppointmentStatus.IN_CONSULTATION):
        raise HTTPException(
            status_code=400, detail=f"当前状态不可开始看诊: {appt.status}"
        )

    if appt.scheduled_date != date.today():
        raise HTTPException(
            status_code=400, detail="只能看诊当天的预约"
        )

    appt.status = AppointmentStatus.IN_CONSULTATION
    await db.commit()
    return {"status": "ok", "new_status": appt.status.value}


# ─── 处方 ───


@router.post("/prescriptions", response_model=PrescriptionOut, status_code=201)
async def create_prescription(
    req: CreatePrescriptionRequest,
    user: User = Depends(require_role(UserRole.DOCTOR)),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Appointment).where(Appointment.id == req.appointment_id)
    )
    appt = result.scalar_one_or_none()
    if not appt:
        raise HTTPException(status_code=404, detail="预约不存在")

    doctor_result = await db.execute(select(Doctor).where(Doctor.user_id == user.id))
    doctor = doctor_result.scalar_one_or_none()
    if not doctor or appt.doctor_id != doctor.id:
        raise HTTPException(status_code=403, detail="非本人患者")

    existing = await db.execute(
        select(Prescription)
        .options(joinedload(Prescription.items))
        .where(Prescription.appointment_id == appt.id)
    )
    old_pres = existing.unique().scalar_one_or_none()

    # 重开方：复用已有处方，更新医嘱项
    if old_pres and not old_pres.review_outcome:
        # 清除旧医嘱项
        for item in list(old_pres.items):
            await db.delete(item)
        await db.flush()
        pres = old_pres
        visit = None  # 已有 visit_record，不重复创建
    elif (
        old_pres
        and old_pres.review_outcome
        and old_pres.review_outcome.value == "BLOCK"
    ):
        # 被驳回的处方允许直接重新提交，无需先走 reopen 接口
        # 保留历史审核记录，重置审核状态
        if old_pres.review_outcome.value != "PENDING":
            old_history = dict(old_pres.review_detail or {})
            old_history["previous_outcome"] = old_pres.review_outcome.value
            old_history["previous_score"] = old_pres.review_score
            old_pres.review_detail = old_history
        old_pres.review_outcome = None
        old_pres.review_score = None
        for item in list(old_pres.items):
            await db.delete(item)
        await db.flush()
        pres = old_pres
        visit = None
    elif old_pres:
        raise HTTPException(
            status_code=409, detail="该预约已有处方，如需重开请走重开流程"
        )
    else:
        pres = None
        visit = None

    # 创建或更新就诊记录
    if visit is not False:  # None = 需要创建, False = 跳过
        existing_visit = await db.execute(
            select(VisitRecord).where(VisitRecord.appointment_id == appt.id)
        )
        visit = existing_visit.scalar_one_or_none()
        if visit:
            visit.diagnosis = req.diagnosis
            visit.chief_complaint = req.chief_complaint
            visit.physical_exam = req.physical_exam
            visit.notes = req.notes
        else:
            visit = VisitRecord(
                appointment_id=appt.id,
                doctor_id=user.id,
                patient_id=appt.patient_id,
                diagnosis=req.diagnosis,
                chief_complaint=req.chief_complaint,
                physical_exam=req.physical_exam,
                notes=req.notes,
            )
            db.add(visit)
    await db.flush()

    if pres is None:
        pres = Prescription(
            appointment_id=appt.id,
            doctor_id=user.id,
            patient_id=appt.patient_id,
        )
        db.add(pres)
        await db.flush()

    for item in req.items:
        pi = PrescriptionItem(
            prescription_id=pres.id,
            drug_name=item.drug_name,
            dosage=item.dosage,
            frequency=item.frequency,
            duration=item.duration,
            type=item.type,
            extra=item.extra,
        )
        db.add(pi)

    appt.status = AppointmentStatus.PRESCRIPTION_REVIEW
    await db.commit()

    # 用 joinedload 重查，避免 MissingGreenlet
    result = await db.execute(
        select(Prescription)
        .options(joinedload(Prescription.items))
        .where(Prescription.id == pres.id)
    )
    full_prescription = result.unique().scalar_one()

    from app.tasks.review_tasks import run_ai_review

    run_ai_review.delay(full_prescription.id)

    return full_prescription


@router.get("/prescriptions/{prescription_id}")
async def get_prescription(
    prescription_id: int,
    user: User = Depends(require_role(UserRole.DOCTOR)),
    db: AsyncSession = Depends(get_db),
):
    """获取处方详情（含医嘱项和审核记录）"""
    pres = (
        (
            await db.execute(
                select(Prescription)
                .options(joinedload(Prescription.items))
                .where(Prescription.id == prescription_id)
            )
        )
        .unique()
        .scalar_one_or_none()
    )
    if not pres:
        raise HTTPException(status_code=404, detail="处方不存在")
    if pres.doctor_id != user.id:
        raise HTTPException(status_code=403, detail="无权查看")
    # 加载关联的就诊记录（诊断/主诉/查体/备注）
    from app.models.visit_record import VisitRecord

    visit = (
        await db.execute(
            select(VisitRecord).where(VisitRecord.appointment_id == pres.appointment_id)
        )
    ).scalar_one_or_none()
    from app.schemas.prescription import PrescriptionOut

    result = PrescriptionOut.model_validate(pres)
    merged = result.model_dump()
    if visit:
        merged["diagnosis"] = visit.diagnosis
        merged["chief_complaint"] = visit.chief_complaint
        merged["physical_exam"] = visit.physical_exam
        merged["notes"] = visit.notes
    return merged


@router.get("/prescriptions/{prescription_id}/review")
async def get_review_result(
    prescription_id: int,
    user: User = Depends(require_role(UserRole.DOCTOR)),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Prescription)
        .options(
            joinedload(Prescription.items),
            joinedload(Prescription.agent_scores),
        )
        .where(Prescription.id == prescription_id)
    )
    prescription = result.unique().scalar_one_or_none()
    if not prescription:
        raise HTTPException(status_code=404, detail="处方不存在")
    if prescription.doctor_id != user.id:
        raise HTTPException(status_code=403, detail="无权查看")

    return {
        "id": prescription.id,
        "appointment_id": prescription.appointment_id,
        "review_outcome": (
            prescription.review_outcome.value
            if prescription.review_outcome
            else "PENDING"
        ),
        "review_score": prescription.review_score,
        "review_detail": prescription.review_detail,
        "items": [
            {
                "drug_name": i.drug_name,
                "dosage": i.dosage,
                "frequency": i.frequency,
                "duration": i.duration,
            }
            for i in prescription.items
        ],
        "agent_scores": [
            {
                "agent_role": s.agent_role,
                "hit_rate": s.hit_rate,
                "miss_rate": s.miss_rate,
            }
            for s in prescription.agent_scores
        ],
    }


# ─── 处方重开 ───


@router.post("/prescriptions/{prescription_id}/reopen")
async def reopen_prescription(
    prescription_id: int,
    user: User = Depends(require_role(UserRole.DOCTOR)),
    db: AsyncSession = Depends(get_db),
):
    pres = (
        (
            await db.execute(
                select(Prescription)
                .options(joinedload(Prescription.items))
                .where(Prescription.id == prescription_id)
            )
        )
        .unique()
        .scalar_one_or_none()
    )
    if not pres:
        raise HTTPException(status_code=404, detail="处方不存在")
    if pres.doctor_id != user.id:
        raise HTTPException(status_code=403, detail="无权操作")

    appt = (
        await db.execute(
            select(Appointment).where(Appointment.id == pres.appointment_id)
        )
    ).scalar_one_or_none()
    if not appt:
        raise HTTPException(status_code=404, detail="关联预约不存在")

    # 加载就诊记录获取诊断/主诉/查体/备注
    from app.models.visit_record import VisitRecord

    visit = (
        await db.execute(
            select(VisitRecord).where(VisitRecord.appointment_id == appt.id)
        )
    ).scalar_one_or_none()

    # 保留历史审核记录，只重置审核状态
    if pres.review_outcome and pres.review_outcome.value != "PENDING":
        old_history = dict(pres.review_detail or {})
        old_history["previous_outcome"] = pres.review_outcome.value
        old_history["previous_score"] = pres.review_score
        pres.review_detail = old_history
    pres.review_outcome = None
    pres.review_score = None
    await db.commit()

    return {
        "id": pres.id,
        "status": "reopened",
        "block_count": appt.block_count,
        "previous": {
            "diagnosis": visit.diagnosis or "" if visit else "",
            "chief_complaint": visit.chief_complaint or "" if visit else "",
            "physical_exam": visit.physical_exam or "" if visit else "",
            "notes": visit.notes or "" if visit else "",
            "items": [
                {
                    "drug_name": i.drug_name,
                    "dosage": i.dosage or "",
                    "frequency": i.frequency or "",
                    "duration": i.duration or "",
                    "type": i.type,
                }
                for i in pres.items
            ],
        },
    }


# ─── 触发康复指导 ───


@router.post("/appointments/{appointment_id}/dispense")
async def dispense_appointment(
    appointment_id: int,
    user: User = Depends(require_role(UserRole.DOCTOR)),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Appointment)
        .options(joinedload(Appointment.prescription).joinedload(Prescription.items))
        .where(Appointment.id == appointment_id)
    )
    appt = result.unique().scalar_one_or_none()
    if not appt:
        raise HTTPException(status_code=404, detail="预约不存在")
    if appt.status != AppointmentStatus.DISPENSING:
        raise HTTPException(status_code=400, detail="当前状态不可取药")

    appt.status = AppointmentStatus.DISPENSED
    await db.commit()

    if appt.prescription:
        from app.tasks.review_tasks import generate_recovery

        generate_recovery.delay(
            appointment_id=appt.id,
            prescription_id=appt.prescription.id,
        )

    return {"status": "ok", "message": "取药完成，康复指导生成中"}


# ─── 排班 ───


@router.get("/schedules")
async def my_schedules(
    user: User = Depends(require_role(UserRole.DOCTOR)),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Doctor).where(Doctor.user_id == user.id))
    doctor = result.scalar_one_or_none()
    if not doctor:
        raise HTTPException(status_code=404, detail="医生信息不存在")

    from app.models.schedule import Schedule as Sched

    sched_result = await db.execute(
        select(Sched)
        .where(Sched.doctor_id == doctor.id)
        .order_by(Sched.date, Sched.period)
    )
    return sched_result.scalars().all()


# ─── 评价查看 ───


@router.get("/reviews")
async def my_reviews(
    user: User = Depends(require_role(UserRole.DOCTOR)),
    db: AsyncSession = Depends(get_db),
):
    doctor_result = await db.execute(select(Doctor).where(Doctor.user_id == user.id))
    doctor = doctor_result.scalar_one_or_none()
    if not doctor:
        raise HTTPException(status_code=404, detail="医生信息不存在")

    from app.models.review import Review

    result = await db.execute(
        select(Review)
        .where(Review.doctor_id == doctor.id)
        .order_by(Review.created_at.desc())
    )
    return result.scalars().all()
