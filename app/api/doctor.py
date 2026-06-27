from __future__ import annotations

import asyncio
import logging

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.auth import require_role
from app.database import get_db, async_session as a_sess
from app.models.user import User, UserRole
from app.models.doctor import Doctor
from app.models.appointment import Appointment, AppointmentStatus
from app.models.prescription import Prescription, PrescriptionItem, ReviewOutcome
from app.schemas.appointment import AppointmentDetailOut
from app.schemas.prescription import (
    CreatePrescriptionRequest,
    PrescriptionOut,
)

router = APIRouter(prefix="/api/doctor", tags=["医生端"])

_pending_tasks: list = []
_log = logging.getLogger(__name__)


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
        )
        .where(Appointment.doctor_id == doctor.id)
        .order_by(Appointment.scheduled_date, Appointment.period)
    )
    return result.unique().scalars().all()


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
        select(Prescription).where(Prescription.appointment_id == appt.id)
    )
    if existing.scalar_one_or_none():
        raise HTTPException(
            status_code=409, detail="该预约已有处方，如需重开请走重开流程"
        )

    prescription = Prescription(
        appointment_id=appt.id,
        doctor_id=user.id,
        patient_id=appt.patient_id,
    )
    db.add(prescription)
    prescription.items = []  # 初始化，阻止后续赋值触发 lazy load
    await db.flush()

    for item in req.items:
        pi = PrescriptionItem(
            prescription_id=prescription.id,
            drug_name=item.drug_name,
            dosage=item.dosage,
            frequency=item.frequency,
            duration=item.duration,
        )
        db.add(pi)

    appt.status = AppointmentStatus.PRESCRIPTION_REVIEW
    await db.commit()

    # 用 joinedload 重查，避免 MissingGreenlet
    result = await db.execute(
        select(Prescription)
        .options(joinedload(Prescription.items))
        .where(Prescription.id == prescription.id)
    )
    full_prescription = result.unique().scalar_one()

    # 用 BackgroundTasks 确保审核在事件循环内执行
    asyncio.ensure_future(_run_ai_review_standalone(full_prescription.id))

    return full_prescription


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


# ─── AI 审核触发 ───


async def _run_ai_review_standalone(prescription_id: int):
    """独立 session 执行 AI 审核，避免 MissingGreenlet"""
    print(f"[REVIEW] Starting review for prescription {prescription_id}", flush=True)
    from app.agents.review import current_review_strategy
    from app.rag.retriever import retrieve_by_drugs
    from app.models.agent_score import AgentScore

    async with a_sess() as db:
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
            return

        patient = (
            await db.execute(select(User).where(User.id == pres.patient_id))
        ).scalar_one_or_none()
        patient_info = patient.profile_json or {} if patient else {}

        # RAG 检索
        drug_names = [i.drug_name for i in pres.items]
        rag_context = await retrieve_by_drugs(db, drug_names, top_k=5)

        # 执行审核
        try:
            result = await current_review_strategy(
                prescription_items=[
                    {
                        "drug_name": i.drug_name,
                        "dosage": i.dosage,
                        "frequency": i.frequency,
                        "duration": i.duration,
                    }
                    for i in pres.items
                ],
                patient_info=patient_info,
                rag_context=rag_context,
            )
        except Exception as exc:
            _log.exception(
                "AI review failed for prescription %d: %s", prescription_id, exc
            )
            pres.review_outcome = None
            pres.review_detail = {
                "error": f"AI review failed: {exc}",
                "status": "pending_review",
            }
            await db.commit()
            return

        pres.review_outcome = ReviewOutcome(result["outcome"])
        pres.review_score = float(result["safety_score"])
        pres.review_detail = result

        appt = (
            await db.execute(
                select(Appointment).where(Appointment.id == pres.appointment_id)
            )
        ).scalar_one_or_none()
        if appt:
            if result["outcome"] == "BLOCK":
                appt.block_count += 1
                appt.status = AppointmentStatus.IN_CONSULTATION
            else:
                appt.status = AppointmentStatus.DISPENSING

        for score_data in result.get("agent_scores", []):
            s = score_data["score"]
            db.add(
                AgentScore(
                    prescription_id=pres.id,
                    agent_role=score_data["agent_role"],
                    hit_rate=float(s.get("hit_rate", 0)),
                    miss_rate=float(s.get("miss_rate", 0)),
                )
            )

        await db.commit()


# ─── 处方重开 ───


@router.post("/prescriptions/{prescription_id}/reopen")
async def reopen_prescription(
    prescription_id: int,
    user: User = Depends(require_role(UserRole.DOCTOR)),
    db: AsyncSession = Depends(get_db),
):
    pres = (
        await db.execute(
            select(Prescription)
            .options(joinedload(Prescription.items))
            .where(Prescription.id == prescription_id)
        )
    ).scalar_one_or_none()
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

    pres.review_outcome = None
    pres.review_score = None
    pres.review_detail = None

    asyncio.create_task(_run_ai_review_standalone(prescription_id))

    return {
        "id": pres.id,
        "status": "reopened",
        "block_count": appt.block_count,
    }


# ─── 触发康复指导 ───


@router.post("/appointments/{appointment_id}/dispense")
async def dispense_appointment(
    appointment_id: int,
    background_tasks: BackgroundTasks,
    user: User = Depends(require_role(UserRole.DOCTOR)),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Appointment)
        .options(joinedload(Appointment.prescription).joinedload(Prescription.items))
        .where(Appointment.id == appointment_id)
    )
    appt = result.scalar_one_or_none()
    if not appt:
        raise HTTPException(status_code=404, detail="预约不存在")
    if appt.status != AppointmentStatus.DISPENSING:
        raise HTTPException(status_code=400, detail="当前状态不可取药")

    appt.status = AppointmentStatus.DISPENSED
    await db.commit()

    if appt.prescription:
        background_tasks.add_task(
            _generate_recovery,
            appointment_id=appt.id,
            prescription_id=appt.prescription.id,
        )

    return {"status": "ok", "message": "取药完成，康复指导生成中"}


async def _generate_recovery(appointment_id: int, prescription_id: int):
    from app.agents.recovery import generate_recovery_guidance

    async with a_sess() as db:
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
            return

        patient = (
            await db.execute(select(User).where(User.id == pres.patient_id))
        ).scalar_one_or_none()

        guidance = await generate_recovery_guidance(
            prescription_items=[
                {
                    "drug_name": i.drug_name,
                    "dosage": i.dosage,
                    "frequency": i.frequency,
                    "duration": i.duration,
                }
                for i in pres.items
            ],
            patient_info=patient.profile_json if patient else {},
        )

        appt = (
            await db.execute(
                select(Appointment).where(Appointment.id == appointment_id)
            )
        ).scalar_one_or_none()
        if appt:
            appt.status = AppointmentStatus.RECOVERY
            appt.triage_result = {"recovery_guidance": guidance}
            await db.commit()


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
