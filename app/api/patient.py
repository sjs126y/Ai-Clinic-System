from __future__ import annotations

import json
from datetime import datetime, timedelta
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.database import get_db, async_session
from app.auth import get_current_user
from app.models.user import User, UserRole
from app.models.doctor import Doctor
from app.models.schedule import Schedule
from app.models.appointment import Appointment, AppointmentStatus
from app.models.prescription import Prescription
from app.models.review import Review
from app.redis_client import get_redis
from app.schemas.auth import DoctorPublic
from app.schemas.appointment import (
    AppointmentOut,
    AppointmentDetailOut,
    CreateAppointmentRequest,
    DepartmentOut,
    ScheduleOut,
)
from app.schemas.review import CreateReviewRequest, ReviewOut
from app.rate_limit import triage_limiter
from app.agents.memory import MemoryProvider
from app.config import settings
from app.agents.triage.adapter import TriageAdapter

router = APIRouter(
    prefix="/api/patient",
    tags=["患者端"],
    responses={401: {"description": "未登录或 token 过期"}},
)


# ─── 科室 ───


@router.get("/departments", response_model=list[DepartmentOut])
async def list_departments(db: AsyncSession = Depends(get_db)):
    from app.entity_cache import get_departments as cached_depts

    data = await cached_depts()
    return [DepartmentOut(**d) for d in data]


# ─── 医生 ───


@router.get("/doctors", response_model=list[DoctorPublic])
async def list_doctors(
    department_id: int | None = Query(None),
    date: str | None = Query(None),
    gender: str | None = Query(None),
    db: AsyncSession = Depends(get_db),
):
    """患者端查医生，缓存全量 + 内存过滤"""
    from app.entity_cache import get_doctors_patient_view

    data = await get_doctors_patient_view(department_id, date, gender)
    return [DoctorPublic(**d) for d in data]


@router.get("/doctors/{doctor_id}", response_model=DoctorPublic)
async def get_doctor(doctor_id: int, db: AsyncSession = Depends(get_db)):
    from app.entity_cache import get_doctor_patient_view

    data = await get_doctor_patient_view(doctor_id)
    if not data:
        raise HTTPException(status_code=404, detail="医生不存在")
    return DoctorPublic(**data)


# ─── 排班 ───


@router.get("/schedules", response_model=list[ScheduleOut])
async def list_schedules(
    doctor_id: int = Query(...),
    date_from: str | None = Query(None),
    date_to: str | None = Query(None),
    days: int = Query(7, description="查询未来N天的排班，默认7天"),
    db: AsyncSession = Depends(get_db),
):
    import datetime as _dt

    stmt = select(Schedule).where(Schedule.doctor_id == doctor_id)
    if date_from:
        try:
            from_date = _dt.date.fromisoformat(date_from)
        except ValueError:
            raise HTTPException(status_code=400, detail="date_from 格式错误，应为 YYYY-MM-DD")
        stmt = stmt.where(Schedule.date >= from_date)
    elif days > 0:
        stmt = stmt.where(Schedule.date >= _dt.date.today())
    if date_to:
        try:
            to_date = _dt.date.fromisoformat(date_to)
        except ValueError:
            raise HTTPException(status_code=400, detail="date_to 格式错误，应为 YYYY-MM-DD")
        stmt = stmt.where(Schedule.date <= to_date)
    elif days > 0:
        stmt = stmt.where(Schedule.date <= _dt.date.today() + _dt.timedelta(days=days))
    stmt = stmt.order_by(Schedule.date, Schedule.period)
    result = await db.execute(stmt)
    schedules = result.scalars().all()

    # 以实际活跃预约数为准计算余量，避免 booked_count/Redis 缓存不一致导致可约满但仍显示有余号
    active_statuses = [
        AppointmentStatus.PENDING,
        AppointmentStatus.TRIAGE,
        AppointmentStatus.CONFIRMED,
        AppointmentStatus.IN_CONSULTATION,
        AppointmentStatus.PRESCRIPTION_REVIEW,
        AppointmentStatus.DISPENSING,
        AppointmentStatus.DISPENSED,
        AppointmentStatus.RECOVERY,
    ]
    counts_result = await db.execute(
        select(
            Appointment.scheduled_date,
            Appointment.period,
            func.count().label("active_count"),
        )
        .where(
            Appointment.doctor_id == doctor_id,
            Appointment.status.in_(active_statuses),
        )
        .group_by(Appointment.scheduled_date, Appointment.period)
    )
    active_counts = {
        (row.scheduled_date, row.period): row.active_count
        for row in counts_result.all()
    }

    from app.schedule_cache import set_available

    out = []
    for s in schedules:
        active = active_counts.get((s.date, s.period.value), 0)
        available = max(s.max_patients - active, 0)
        await set_available(s.doctor_id, s.date, s.period.value, available)
        out.append(
            ScheduleOut(
                id=s.id,
                doctor_id=s.doctor_id,
                date=s.date,
                period=s.period.value,
                max_patients=s.max_patients,
                booked_count=active,
                available=available,
            )
        )
    return out


# ─── 预约 ───


@router.post("/appointments", response_model=AppointmentOut, status_code=201)
async def create_appointment(
    req: CreateAppointmentRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    if user.role == UserRole.ADMIN and req.patient_id:
        actual_patient_id = req.patient_id
    elif user.role == UserRole.PATIENT:
        actual_patient_id = user.id
    else:
        raise HTTPException(status_code=403, detail="仅患者或管理员可预约")

    # 检查是否已有同医生未完成预约
    active_statuses = [
        AppointmentStatus.CONFIRMED,
        AppointmentStatus.IN_CONSULTATION,
        AppointmentStatus.PRESCRIPTION_REVIEW,
        AppointmentStatus.DISPENSING,
    ]
    existing_active = await db.execute(
        select(Appointment)
        .where(
            Appointment.patient_id == actual_patient_id,
            Appointment.doctor_id == req.doctor_id,
            Appointment.status.in_(active_statuses),
        )
        .limit(1)
    )
    if existing_active.scalar_one_or_none():
        raise HTTPException(
            status_code=409, detail="您已有该医生的进行中预约，请先完成后再预约"
        )

    # 检查是否已预约相同时段
    existing_slot = await db.execute(
        select(Appointment)
        .where(
            Appointment.patient_id == actual_patient_id,
            Appointment.scheduled_date == req.scheduled_date,
            Appointment.period == req.period,
            Appointment.status.in_(active_statuses),
        )
        .limit(1)
    )
    if existing_slot.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="您已预约该时段，请选择其他时间")

    result = await db.execute(
        select(Schedule).where(Schedule.id == req.schedule_id).with_for_update()
    )
    schedule = result.scalar_one_or_none()
    if not schedule:
        raise HTTPException(status_code=404, detail="排班不存在")
    # 统计该排班当前有效预约数（不依赖 booked_count，避免计数器漂移）
    active_statuses = [
        AppointmentStatus.PENDING,
        AppointmentStatus.TRIAGE,
        AppointmentStatus.CONFIRMED,
        AppointmentStatus.IN_CONSULTATION,
        AppointmentStatus.PRESCRIPTION_REVIEW,
        AppointmentStatus.DISPENSING,
        AppointmentStatus.DISPENSED,
        AppointmentStatus.RECOVERY,
    ]
    active_count_result = await db.execute(
        select(func.count())
        .select_from(Appointment)
        .where(
            Appointment.doctor_id == req.doctor_id,
            Appointment.scheduled_date == req.scheduled_date,
            Appointment.period == req.period,
            Appointment.status.in_(active_statuses),
        )
    )
    active_count = active_count_result.scalar() or 0
    if active_count >= schedule.max_patients:
        raise HTTPException(status_code=409, detail="该时段已约满")

    schedule.booked_count += 1

    # Redis 排班余量减 1
    from app.schedule_cache import decr_available

    await decr_available(req.doctor_id, req.scheduled_date, req.period)

    appointment = Appointment(
        patient_id=actual_patient_id,
        doctor_id=req.doctor_id,
        department_id=req.department_id,
        scheduled_date=req.scheduled_date,
        period=req.period,
        status=AppointmentStatus.PENDING,  # 需支付后确认
    )
    db.add(appointment)
    await db.commit()

    # 重新查询加载关系字段
    result = await db.execute(
        select(Appointment)
        .options(
            joinedload(Appointment.doctor).joinedload(Doctor.user),
            joinedload(Appointment.department),
        )
        .where(Appointment.id == appointment.id)
    )
    return result.scalar_one()


@router.patch("/appointments/{appointment_id}/cancel")
async def cancel_appointment(
    appointment_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """患者取消预约（CONFIRMED/PENDING/TRIAGE 状态可取消）"""
    result = await db.execute(
        select(Appointment).where(Appointment.id == appointment_id)
    )
    appt = result.scalar_one_or_none()
    if not appt:
        raise HTTPException(status_code=404, detail="预约不存在")
    if appt.patient_id != user.id:
        raise HTTPException(status_code=403, detail="无权操作")
    if appt.status not in (
        AppointmentStatus.CONFIRMED,
        AppointmentStatus.PENDING,
        AppointmentStatus.TRIAGE,
    ):
        raise HTTPException(
            status_code=400, detail="仅待支付/预问诊/已确认的预约可取消"
        )

    appt.status = AppointmentStatus.CANCELLED
    # 退款挂号费
    from app.models.payment import Payment as PaymentModel, PaymentStatus, PaymentType
    from sqlalchemy import update

    await db.execute(
        update(PaymentModel)
        .where(
            PaymentModel.appointment_id == appointment_id,
            PaymentModel.type == PaymentType.REGISTRATION,
            PaymentModel.status == PaymentStatus.PAID,
        )
        .values(status=PaymentStatus.REFUNDED)
    )
    # 释放排班名额
    from app.models.schedule import Schedule as SchedModel

    if appt.scheduled_date and appt.period:
        sched_result = await db.execute(
            select(SchedModel).where(
                SchedModel.doctor_id == appt.doctor_id,
                SchedModel.date == appt.scheduled_date,
                SchedModel.period == appt.period,
            )
        )
        schedule = sched_result.scalar_one_or_none()
        if schedule and schedule.booked_count > 0:
            schedule.booked_count -= 1

    # Redis 排班余量释放 1 个名额
    from app.schedule_cache import incr_available

    if appt.scheduled_date and appt.period:
        await incr_available(appt.doctor_id, appt.scheduled_date, appt.period)

    await db.commit()
    return {"status": "ok", "message": "预约已取消"}


@router.post("/appointments/{appointment_id}/pickup")
async def pickup_appointment(
    appointment_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """患者确认取药（DISPENSING → DISPENSED → 触发康复指导）"""
    result = await db.execute(
        select(Appointment)
        .options(joinedload(Appointment.prescription).joinedload(Prescription.items))
        .where(Appointment.id == appointment_id)
    )
    appt = result.scalar_one_or_none()
    if not appt:
        raise HTTPException(status_code=404, detail="预约不存在")
    if appt.patient_id != user.id:
        raise HTTPException(status_code=403, detail="无权操作")
    if appt.status != AppointmentStatus.DISPENSING:
        raise HTTPException(
            status_code=400, detail="当前状态不可取药，请等待 AI 审核完成"
        )

    appt.status = AppointmentStatus.DISPENSED
    await db.commit()

    # 触发 AI 康复指导
    if appt.prescription:
        from app.tasks.review_tasks import generate_recovery

        generate_recovery.delay(
            appointment_id=appt.id,
            prescription_id=appt.prescription.id,
        )

    return {"status": "ok", "message": "取药确认完成，AI 康复指导生成中"}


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
        .where(
            Appointment.patient_id == user.id,
            Appointment.status != AppointmentStatus.CANCELLED,
        )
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
            joinedload(Appointment.prescription).joinedload(Prescription.items),
            joinedload(Appointment.visit_record),
        )
        .where(Appointment.id == appointment_id)
    )
    appt = result.unique().scalar_one_or_none()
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
    await db.commit()
    await db.refresh(review)

    # 重新计算医生平均评分（含刚提交的评价）
    result2 = await db.execute(select(Review).where(Review.doctor_id == req.doctor_id))
    all_reviews = result2.scalars().all()
    if all_reviews:
        new_avg = round(sum(r.rating for r in all_reviews) / len(all_reviews), 2)
        doc_result = await db.execute(select(Doctor).where(Doctor.id == req.doctor_id))
        doctor = doc_result.scalar_one_or_none()
        if doctor:
            doctor.rating_avg = new_avg
        await db.commit()

    return review


# ─── AI 预问诊 ───

# Adapter 单例（依赖 Redis，延迟初始化）
_triage_adapter: TriageAdapter | None = None


def _get_triage_adapter() -> TriageAdapter:
    global _triage_adapter
    if _triage_adapter is None:
        memory = MemoryProvider(
            redis=get_redis(),
            prefix="agent:memory",
            ttl=1800,
            max_messages=50,
        )
        _triage_adapter = TriageAdapter(memory=memory, mode=settings.agent_mode)
    return _triage_adapter


# DB 兜底缓存 TTL（Redis 30 分钟过期后仍可从 DB 恢复，但 DB 也不是永久）
_TRIAGE_CARD_TTL_SECONDS = 7 * 24 * 3600  # 7 天


def _wrap_triage_cache(data: dict[str, Any]) -> dict[str, Any]:
    return {
        "data": data,
        "expires_at": (
            datetime.utcnow() + timedelta(seconds=_TRIAGE_CARD_TTL_SECONDS)
        ).isoformat(),
    }


def _unwrap_triage_cache(cached: Any) -> dict[str, Any] | None:
    """解包并校验 DB 兜底缓存；过期或老格式返回 None"""
    if not cached or not isinstance(cached, dict):
        return None
    # 老格式是 plain dict，没有 expires_at，按过期处理避免永久残留
    if "data" not in cached or "expires_at" not in cached:
        return None
    try:
        expires_at = datetime.fromisoformat(cached["expires_at"])
    except Exception:
        return None
    if expires_at < datetime.utcnow():
        return None
    return cached.get("data")


@router.get("/triage/history")
async def get_triage_history(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """获取可展示的对话历史 + 卡片数据（Redis 优先，DB 兜底，DB 兜底带 TTL）"""
    if not get_redis():
        raise HTTPException(status_code=503, detail="Redis 不可用")
    adapter = _get_triage_adapter()
    result = await adapter.memory.get_display_history(str(user.id))

    # Redis 无卡片/问题时，从用户 profile 兜底；过期则清理
    if user.profile_json:
        profile_json = dict(user.profile_json)
        dirty = False

        if not result.get("card"):
            cached_card = _unwrap_triage_cache(profile_json.get("triage_card"))
            if cached_card:
                result["card"] = cached_card
            elif "triage_card" in profile_json:
                profile_json.pop("triage_card", None)
                dirty = True

        cached_question = _unwrap_triage_cache(profile_json.get("triage_question_card"))
        if cached_question:
            result["pending_question"] = cached_question
        elif "triage_question_card" in profile_json:
            profile_json.pop("triage_question_card", None)
            dirty = True

        if dirty:
            user.profile_json = profile_json
            db.add(user)
            await db.commit()
    return result


@router.delete("/triage/history")
async def clear_triage_history(
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """清除对话历史及持久化卡片"""
    if not get_redis():
        raise HTTPException(status_code=503, detail="Redis 不可用")
    adapter = _get_triage_adapter()
    await adapter.memory.clear(str(user.id))
    # 同时清掉 DB 兜底的卡片/问题，避免清除后刷新又出现
    if user.profile_json:
        new_profile = dict(user.profile_json)
        new_profile.pop("triage_card", None)
        new_profile.pop("triage_question_card", None)
        user.profile_json = new_profile
        db.add(user)
        await db.commit()
    return {"status": "ok"}


@router.post("/triage/start")
async def start_triage(
    message: str,
    request: Request,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _rate: None = Depends(triage_limiter),
):
    """开始或继续 AI 预问诊"""
    if not get_redis():
        raise HTTPException(status_code=503, detail="Redis 不可用")

    # 将 PENDING 预约推进到 TRIAGE 状态
    if user.role == UserRole.PATIENT:
        from app.models.appointment import Appointment as ApptModel

        pending_appt = await db.execute(
            select(ApptModel)
            .where(
                ApptModel.patient_id == user.id,
                ApptModel.status == AppointmentStatus.PENDING,
            )
            .limit(1)
        )
        appt = pending_appt.scalar_one_or_none()
        if appt:
            appt.status = AppointmentStatus.TRIAGE
            await db.commit()

    return await _run_triage(message, user, db)


async def _run_triage(message: str, user: User, db: AsyncSession):
    """预问诊核心逻辑（start/answer 共用）"""
    adapter = _get_triage_adapter()
    result = await adapter.run(
        user_id=user.id,
        message=message,
        profile_json=user.profile_json
        if not await adapter.memory.load(str(user.id))
        else None,
    )
    profile_json = dict(user.profile_json or {})

    if result.get("type") == "complete":
        card_data = dict(result["data"])
        # 查找 dept_id
        dept_name = card_data.get("recommended_department", "")
        if dept_name:
            from app.models.department import Department

            async with async_session() as s:
                q = await s.execute(
                    select(Department).where(Department.name == dept_name)
                )
                dept = q.scalar_one_or_none()
                if dept:
                    card_data["dept_id"] = dept.id
        history = await adapter.memory.load(str(user.id))
        history.append(
            {"role": "system", "card": json.dumps(card_data, ensure_ascii=False)}
        )
        await adapter.memory.save(str(user.id), history)
        # 完成时保存推荐卡片，并清理未答问题（DB 兜底带 TTL）
        profile_json["triage_card"] = _wrap_triage_cache(card_data)
        profile_json.pop("triage_question_card", None)
        user.profile_json = profile_json
        db.add(user)
        await db.commit()
    elif result.get("type") == "question":
        # 把当前问题卡片持久化，离开页面再回来能继续作答（DB 兜底带 TTL）
        profile_json["triage_question_card"] = _wrap_triage_cache(result["data"])
        user.profile_json = profile_json
        db.add(user)
        await db.commit()
    return result


@router.post("/triage/answer")
async def answer_triage_question(
    question_id: str = "",
    answer: str = "",
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    _rate: None = Depends(triage_limiter),
):
    """患者回答 Agent 的追问"""
    return await _run_triage(answer, user, db)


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


# ─── 药品搜索 ───


@router.get("/medicines")
async def search_medicines(
    search: str = "",
    category: str = "",
    limit: int = Query(10, ge=1, le=100),
    user: User = Depends(get_current_user),
):
    """搜索药品/项目名（从 Redis 缓存取，毫秒级响应）"""
    if not get_redis():
        raise HTTPException(status_code=503, detail="Redis 不可用")
    from app.cache import search_medicines as search_cache

    results = await search_cache(get_redis(), query=search, category=category, limit=limit)
    return results
