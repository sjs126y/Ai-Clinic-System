from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.database import get_db
from app.auth import get_current_user
from app.models.user import User, UserRole
from app.models.doctor import Doctor
from app.models.department import Department
from app.models.schedule import Schedule
from app.models.appointment import Appointment, AppointmentStatus
from app.models.review import Review
from app import main as _main  # 动态取 redis，避免模块初始化时绑定 None
from app.schemas.auth import DoctorPublic
from app.schemas.appointment import (
    AppointmentOut,
    AppointmentDetailOut,
    CreateAppointmentRequest,
    DepartmentOut,
    ScheduleOut,
)
from app.schemas.review import CreateReviewRequest, ReviewOut

router = APIRouter(prefix="/api/patient", tags=["患者端"])


# ─── 科室 ───


@router.get("/departments", response_model=list[DepartmentOut])
async def list_departments(db: AsyncSession = Depends(get_db)):
    result = await db.execute(select(Department).order_by(Department.name))
    return result.scalars().all()


# ─── 医生 ───


@router.get("/doctors", response_model=list[DoctorPublic])
async def list_doctors(
    department_id: int | None = Query(None),
    date: str | None = Query(None),  # YYYY-MM-DD
    gender: str | None = Query(None),
    db: AsyncSession = Depends(get_db),
):
    """患者端查医生，不暴露 rating_avg，不支持 sort_by_score"""
    stmt = select(Doctor).options(
        joinedload(Doctor.user), joinedload(Doctor.department)
    )

    if department_id:
        stmt = stmt.where(Doctor.department_id == department_id)
    if date:
        # 只返回当天有排班的医生
        stmt = (
            stmt.join(Schedule, Schedule.doctor_id == Doctor.id)
            .where(Schedule.date == date)
            .distinct()
        )

    result = await db.execute(stmt)
    doctors = result.scalars().all()

    # 性别过滤在 Python 层做（用户表不在 join 中）
    if gender:
        doctors = [d for d in doctors if d.user and d.user.gender == gender]

    return doctors


@router.get("/doctors/{doctor_id}", response_model=DoctorPublic)
async def get_doctor(doctor_id: int, db: AsyncSession = Depends(get_db)):
    result = await db.execute(
        select(Doctor)
        .options(joinedload(Doctor.user), joinedload(Doctor.department))
        .where(Doctor.id == doctor_id)
    )
    doctor = result.scalar_one_or_none()
    if not doctor:
        raise HTTPException(status_code=404, detail="医生不存在")
    return doctor


# ─── 排班 ───


@router.get("/schedules", response_model=list[ScheduleOut])
async def list_schedules(
    doctor_id: int = Query(...),
    date_from: str | None = Query(None),
    date_to: str | None = Query(None),
    db: AsyncSession = Depends(get_db),
):
    stmt = select(Schedule).where(Schedule.doctor_id == doctor_id)
    if date_from:
        stmt = stmt.where(Schedule.date >= date_from)
    if date_to:
        stmt = stmt.where(Schedule.date <= date_to)
    stmt = stmt.order_by(Schedule.date, Schedule.period)
    result = await db.execute(stmt)
    schedules = result.scalars().all()
    # 追加 available 字段
    return [
        ScheduleOut(
            id=s.id,
            doctor_id=s.doctor_id,
            date=s.date,
            period=s.period.value,
            max_patients=s.max_patients,
            booked_count=s.booked_count,
            available=s.max_patients - s.booked_count,
        )
        for s in schedules
    ]


# ─── 预约 ───


@router.post("/appointments", response_model=AppointmentOut, status_code=201)
async def create_appointment(
    req: CreateAppointmentRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if user.role == UserRole.ADMIN and req.patient_id:
        # AI Agent / 管理员代患者创建预约
        actual_patient_id = req.patient_id
    elif user.role == UserRole.PATIENT:
        actual_patient_id = user.id
    else:
        raise HTTPException(status_code=403, detail="仅患者或管理员可预约")

    # SELECT FOR UPDATE 防超卖（不使用 begin()，session 已有隐式事务）
    result = await db.execute(
        select(Schedule).where(Schedule.id == req.schedule_id).with_for_update()
    )
    schedule = result.scalar_one_or_none()
    if not schedule:
        raise HTTPException(status_code=404, detail="排班不存在")
    if schedule.booked_count >= schedule.max_patients:
        raise HTTPException(status_code=409, detail="该时段已约满")

    schedule.booked_count += 1

    appointment = Appointment(
        patient_id=actual_patient_id,
        doctor_id=req.doctor_id,
        department_id=req.department_id,
        scheduled_date=req.scheduled_date,
        period=req.period,
        status=AppointmentStatus.CONFIRMED,
    )
    db.add(appointment)
    await db.commit()

    # 重新查询加载关系字段（doctor, department），避免 MissingGreenlet
    result = await db.execute(
        select(Appointment)
        .options(
            joinedload(Appointment.doctor).joinedload(Doctor.user),
            joinedload(Appointment.department),
        )
        .where(Appointment.id == appointment.id)
    )
    return result.scalar_one()


@router.get("/appointments", response_model=list[AppointmentOut])
async def list_my_appointments(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Appointment)
        .options(
            joinedload(Appointment.doctor).joinedload(Doctor.user),
            joinedload(Appointment.department),
        )
        .where(Appointment.patient_id == user.id)
        .order_by(Appointment.created_at.desc())
    )
    return result.scalars().all()


@router.get("/appointments/{appointment_id}", response_model=AppointmentDetailOut)
async def get_appointment_detail(
    appointment_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Appointment)
        .options(
            joinedload(Appointment.patient),
            joinedload(Appointment.doctor).joinedload(Doctor.user),
            joinedload(Appointment.department),
            joinedload(Appointment.prescription),
        )
        .where(Appointment.id == appointment_id)
    )
    appt = result.scalar_one_or_none()
    if not appt:
        raise HTTPException(status_code=404, detail="预约不存在")
    if appt.patient_id != user.id and user.role != UserRole.ADMIN:
        raise HTTPException(status_code=403, detail="无权查看")
    return appt


# ─── 评价 ───


@router.post(
    "/appointments/{appointment_id}/review", response_model=ReviewOut, status_code=201
)
async def create_review(
    appointment_id: int,
    req: CreateReviewRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    # 校验预约存在且属于当前患者
    result = await db.execute(
        select(Appointment).where(Appointment.id == appointment_id)
    )
    appt = result.scalar_one_or_none()
    if not appt or appt.patient_id != user.id:
        raise HTTPException(status_code=404, detail="预约不存在")
    if appt.status not in [AppointmentStatus.DISPENSED, AppointmentStatus.RECOVERY]:
        raise HTTPException(status_code=400, detail="仅已完成就诊可评价")

    review = Review(
        patient_id=user.id,
        doctor_id=req.doctor_id,
        appointment_id=appointment_id,
        rating=req.rating,
        comment=req.comment,
    )
    db.add(review)

    # 更新医生隐藏分
    result2 = await db.execute(select(Review).where(Review.doctor_id == req.doctor_id))
    all_reviews = result2.scalars().all()
    new_avg = round(sum(r.rating for r in all_reviews) / len(all_reviews), 2)
    doc_result = await db.execute(select(Doctor).where(Doctor.id == req.doctor_id))
    doctor = doc_result.scalar_one_or_none()
    if doctor:
        doctor.rating_avg = new_avg

    await db.commit()
    await db.refresh(review)
    return review


# ─── AI 预问诊 ───


@router.post("/triage/start")
async def start_triage(
    message: str,
    user: User = Depends(get_current_user),
):
    """开始或继续 AI 预问诊，返回 Agent 的下一步"""
    import json

    if not _main.redis:
        raise HTTPException(status_code=503, detail="Redis 不可用")

    session_key = f"triage:{user.id}"
    raw = await _main.redis.get(session_key)
    history = json.loads(raw) if raw else []

    # 清洗残缺历史：移除末尾没有 tool result 的 tool_calls
    if history and history[-1].get("role") == "assistant" and "tool_calls" in history[-1]:
        print("Removing stale tool_calls from history", flush=True)
        history = history[:-1]

    from app.agents.triage import run_triage

    # 自动注入患者 profile 到第一条 system message
    if user.profile_json and not history:
        profile_text = (
            f"患者已有基础信息：{json.dumps(user.profile_json, ensure_ascii=False)}"
        )
        history = [{"role": "system", "content": profile_text}]

    result = await run_triage(user.id, message, history)

    # 保存对话历史到 Redis（保留最近 50 条消息）
    new_history = result["data"].get("conversation_history", history)
    new_history.append({"role": "user", "content": message})
    # 添加 assistant 回复到历史
    if result["type"] == "question" and "message" in result["data"]:
        new_history.append({"role": "assistant", "content": result["data"]["message"]})
    await _main.redis.set(
        session_key, json.dumps(new_history[-50:], ensure_ascii=False), ex=1800
    )

    return result


@router.post("/triage/answer")
async def answer_triage_question(
    question_id: str = "",
    answer: str = "",
    user: User = Depends(get_current_user),
):
    """患者回答 Agent 的追问，等同于 /triage/start 但语义更清晰"""
    return await start_triage(message=answer, user=user)


@router.post("/triage/save-profile")
async def save_triage_profile(
    profile: dict,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """保存 AI 采集的患者基础信息"""
    user.profile_json = profile
    if profile.get("gender"):
        user.gender = profile["gender"]
    await db.commit()
    return {"status": "ok", "profile": profile}
