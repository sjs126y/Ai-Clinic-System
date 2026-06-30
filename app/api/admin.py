from __future__ import annotations


from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.auth import require_role
from app.database import get_db
from app.models.user import User, UserRole
from app.models.doctor import Doctor
from app.models.department import Department
from app.models.schedule import Schedule
from app.models.appointment import Appointment, AppointmentStatus
from app.models.prescription import Prescription, ReviewOutcome
from app.schemas.appointment import (
    AddMedicineRequest,
    CreateDepartmentRequest,
    CreateDoctorRequest,
    CreateScheduleRequest,
    UpdateDepartmentRequest,
    UpdateDoctorRequest,
    UpdateMedicineRequest,
)

router = APIRouter(
    prefix="/api/admin",
    tags=["管理端"],
    responses={401: {"description": "需要管理员权限"}},
)


@router.get("/stats")
async def get_stats(
    user: User = Depends(require_role(UserRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    from datetime import date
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

    # 今日预约
    today = date.today()
    today_count = (
        await db.execute(
            select(func.count())
            .select_from(Appointment)
            .where(Appointment.scheduled_date == today)
        )
    ).scalar()

    # 各状态分布
    status_rows = (
        await db.execute(
            select(Appointment.status, func.count()).group_by(Appointment.status)
        )
    ).all()
    status_breakdown = {s.value: c for s, c in status_rows}

    # 处方审核统计
    from app.models.prescription import Prescription

    total_reviewed = (
        await db.execute(
            select(func.count())
            .select_from(Prescription)
            .where(Prescription.review_outcome.isnot(None))
        )
    ).scalar()
    normal_count = (
        await db.execute(
            select(func.count())
            .select_from(Prescription)
            .where(Prescription.review_outcome == "NORMAL")
        )
    ).scalar()
    warning_count = (
        await db.execute(
            select(func.count())
            .select_from(Prescription)
            .where(Prescription.review_outcome == "WARNING")
        )
    ).scalar()
    block_count = (
        await db.execute(
            select(func.count())
            .select_from(Prescription)
            .where(Prescription.review_outcome == "BLOCK")
        )
    ).scalar()

    return {
        "patients": patient_count,
        "doctors": doctor_count,
        "departments": dept_count,
        "appointments": appt_count,
        "today_appointments": today_count,
        "status_breakdown": status_breakdown,
        "review_stats": {
            "total": total_reviewed,
            "normal": normal_count,
            "warning": warning_count,
            "block": block_count,
        },
    }


# ─── 科室管理 ───


@router.post("/departments", status_code=201)
async def create_department(
    req: CreateDepartmentRequest,
    user: User = Depends(require_role(UserRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    dept = Department(name=req.name, description=req.description)
    db.add(dept)
    await db.commit()
    await db.refresh(dept)
    from app.entity_cache import refresh_departments

    await refresh_departments()
    return dept


@router.put("/departments/{dept_id}")
async def update_department(
    dept_id: int,
    req: UpdateDepartmentRequest,
    user: User = Depends(require_role(UserRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Department).where(Department.id == dept_id))
    dept = result.scalar_one_or_none()
    if not dept:
        raise HTTPException(status_code=404, detail="科室不存在")
    if req.name is not None:
        dept.name = req.name
    if req.description is not None:
        dept.description = req.description
    await db.commit()
    from app.entity_cache import refresh_departments

    await refresh_departments()
    return dept


@router.delete("/departments/{dept_id}")
async def delete_department(
    dept_id: int,
    user: User = Depends(require_role(UserRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    from app.models.doctor import Doctor as DoctorModel

    result = await db.execute(select(Department).where(Department.id == dept_id))
    dept = result.scalar_one_or_none()
    if not dept:
        raise HTTPException(status_code=404, detail="科室不存在")
    # 检查科室下是否有医生
    docs = await db.execute(
        select(DoctorModel).where(DoctorModel.department_id == dept_id)
    )
    if docs.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="科室下有医生，无法删除")
    await db.delete(dept)
    await db.commit()
    from app.entity_cache import refresh_departments

    await refresh_departments()
    return {"status": "ok"}


# ─── 医生管理 ───


@router.post("/doctors", status_code=201)
async def add_doctor(
    req: CreateDoctorRequest,
    user: User = Depends(require_role(UserRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    from app.auth import hash_password

    new_user = User(
        email=req.email,
        password_hash=hash_password("123456"),
        role=UserRole.DOCTOR,
        name=req.name,
    )
    db.add(new_user)
    await db.flush()

    doctor = Doctor(
        user_id=new_user.id,
        department_id=req.department_id,
        title=req.title,
        specialty=req.specialty,
    )
    db.add(doctor)
    await db.commit()
    await db.refresh(doctor)

    # eager load user 关系以便序列化返回
    await db.refresh(doctor, attribute_names=["user"])
    from app.entity_cache import refresh_doctors

    await refresh_doctors()
    return doctor


# ─── 医生编辑/删除 ───


@router.put("/doctors/{doctor_id}")
async def update_doctor(
    doctor_id: int,
    req: UpdateDoctorRequest,
    user: User = Depends(require_role(UserRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(
        select(Doctor).options(joinedload(Doctor.user)).where(Doctor.id == doctor_id)
    )
    doctor = result.scalar_one_or_none()
    if not doctor:
        raise HTTPException(status_code=404, detail="医生不存在")
    if req.title is not None:
        doctor.title = req.title
    if req.specialty is not None:
        doctor.specialty = req.specialty
    if req.department_id is not None:
        doctor.department_id = req.department_id
    if req.tags is not None:
        import json

        doctor.tags = json.loads(req.tags) if req.tags else []
    await db.commit()
    await db.refresh(doctor)
    from app.entity_cache import refresh_doctors

    await refresh_doctors()
    return doctor


@router.delete("/doctors/{doctor_id}")
async def delete_doctor(
    doctor_id: int,
    user: User = Depends(require_role(UserRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    result = await db.execute(select(Doctor).where(Doctor.id == doctor_id))
    doctor = result.scalar_one_or_none()
    if not doctor:
        raise HTTPException(status_code=404, detail="医生不存在")
    # 检查是否有进行中的预约
    active_appt = await db.execute(
        select(Appointment)
        .where(
            Appointment.doctor_id == doctor_id,
            Appointment.status.in_(
                [
                    AppointmentStatus.CONFIRMED,
                    AppointmentStatus.IN_CONSULTATION,
                    AppointmentStatus.PRESCRIPTION_REVIEW,
                    AppointmentStatus.DISPENSING,
                ]
            ),
        )
        .limit(1)
    )
    if active_appt.scalar_one_or_none():
        raise HTTPException(
            status_code=409,
            detail="该医生有进行中的预约，无法删除。请先处理完所有预约后再删除",
        )
    # 先删除该医生的排班，避免外键冲突
    await db.execute(delete(Schedule).where(Schedule.doctor_id == doctor_id))
    # 将该医生的历史预约 doctor_id 置空（进行中的预约已在上文拦截）
    await db.execute(
        update(Appointment)
        .where(Appointment.doctor_id == doctor_id)
        .values(doctor_id=None)
    )

    user_result = await db.execute(select(User).where(User.id == doctor.user_id))
    associated_user = user_result.scalar_one_or_none()
    await db.delete(doctor)
    if associated_user:
        await db.delete(associated_user)
    await db.commit()
    from app.entity_cache import refresh_doctors

    await refresh_doctors()
    return {"status": "ok"}


# ─── 排班管理 ───


@router.post("/schedules", status_code=201)
async def create_schedule(
    req: CreateScheduleRequest,
    user: User = Depends(require_role(UserRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    import datetime as _dt

    # 不允许创建过去日期的排班
    if req.date < _dt.date.today():
        raise HTTPException(status_code=400, detail="不能为过去日期创建排班")
    # 不允许重复（同医生 + 同日期 + 同时段）
    existing = await db.execute(
        select(Schedule)
        .where(
            Schedule.doctor_id == req.doctor_id,
            Schedule.date == req.date,
            Schedule.period == req.period.upper(),
        )
        .limit(1)
    )
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="该医生同时段已有排班")
    sched = Schedule(
        doctor_id=req.doctor_id,
        date=req.date,
        period=req.period.upper(),
        max_patients=req.max_patients,
        booked_count=0,
    )
    db.add(sched)
    await db.commit()
    await db.refresh(sched)
    # 缓存排班余量
    from app.schedule_cache import set_available

    await set_available(
        sched.doctor_id,
        sched.date,
        sched.period,
        sched.max_patients - sched.booked_count,
    )
    return sched


# ─── 药品管理 ───


@router.get("/medicines")
async def list_all_medicines(
    search: str = "",
    category: str = "",
    user: User = Depends(require_role(UserRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    """管理员查看所有药品（含 ID，支持搜索/分类筛选）"""
    from app.models.medicine import Medicine

    stmt = select(Medicine).order_by(Medicine.name)
    if search:
        stmt = stmt.where(Medicine.name.ilike(f"%{search}%"))
    if category:
        stmt = stmt.where(Medicine.category == category)
    # 不限制数量，管理员需要完整列表
    result = await db.execute(stmt)
    return result.scalars().all()


@router.post("/medicines", status_code=201)
async def add_medicine(
    req: AddMedicineRequest,
    user: User = Depends(require_role(UserRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    """管理员添加药品"""
    from app.models.medicine import Medicine

    existing = await db.execute(select(Medicine).where(Medicine.name == req.name))
    if existing.scalar_one_or_none():
        raise HTTPException(status_code=409, detail="药品已存在")
    med = Medicine(
        name=req.name,
        category=req.category,
        common_dosage=req.common_dosage,
        common_frequency=req.common_frequency,
        price=req.price,
        description=req.description,
    )
    db.add(med)
    await db.commit()
    await db.refresh(med)
    # 刷新 Redis 缓存
    from app.main import redis as _redis

    if _redis:
        from app.cache import load_medicines_cache

        await load_medicines_cache(_redis)
    return med


@router.put("/medicines/{medicine_id}")
async def update_medicine(
    medicine_id: int,
    req: UpdateMedicineRequest,
    user: User = Depends(require_role(UserRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    """管理员编辑药品"""
    from app.models.medicine import Medicine

    result = await db.execute(select(Medicine).where(Medicine.id == medicine_id))
    med = result.scalar_one_or_none()
    if not med:
        raise HTTPException(status_code=404, detail="药品不存在")
    if req.name is not None:
        med.name = req.name
    if req.category is not None:
        med.category = req.category
    if req.common_dosage is not None:
        med.common_dosage = req.common_dosage
    if req.common_frequency is not None:
        med.common_frequency = req.common_frequency
    if req.price is not None:
        med.price = req.price
    if req.description is not None:
        med.description = req.description
    await db.commit()
    await db.refresh(med)
    from app.main import redis as _redis

    if _redis:
        from app.cache import load_medicines_cache

        await load_medicines_cache(_redis)
    return med


@router.delete("/medicines/{medicine_id}")
async def delete_medicine(
    medicine_id: int,
    user: User = Depends(require_role(UserRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    """管理员删除药品"""
    from app.models.medicine import Medicine

    result = await db.execute(select(Medicine).where(Medicine.id == medicine_id))
    med = result.scalar_one_or_none()
    if not med:
        raise HTTPException(status_code=404, detail="药品不存在")
    await db.delete(med)
    await db.commit()
    from app.main import redis as _redis

    if _redis:
        from app.cache import load_medicines_cache

        await load_medicines_cache(_redis)
    return {"status": "ok"}


# ─── 处方升级处理 ───


@router.get("/escalations")
async def list_escalations(
    user: User = Depends(require_role(UserRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
):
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
    result = await db.execute(
        select(Appointment)
        .options(joinedload(Appointment.prescription))
        .where(Appointment.id == appointment_id)
    )
    appt = result.unique().scalar_one_or_none()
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
        appt.status = AppointmentStatus.IN_CONSULTATION
        appt.block_count = 0
    else:
        raise HTTPException(status_code=400, detail="decision 必须是 approve 或 reject")

    await db.commit()
    return {"status": "ok", "decision": decision}


# ─── RAG 知识库管理 ───


@router.post("/rag/reingest")
async def rag_reingest(
    user: User = Depends(require_role(UserRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    """重建知识库嵌入（清空 + 重新编码 23 条规则）"""
    from app.rag.ingestion import clear_and_reingest, get_embedding_count

    before = await get_embedding_count(db)
    total = await clear_and_reingest(db)
    await db.commit()
    return {"before": before, "after": total, "status": "ok"}


@router.get("/rag/stats")
async def rag_stats(
    user: User = Depends(require_role(UserRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    """查看知识库统计"""
    from app.rag.ingestion import get_embedding_count
    from sqlalchemy import func
    from app.rag.models import KnowledgeEmbedding

    count = await get_embedding_count(db)
    drugs_result = await db.execute(select(func.distinct(KnowledgeEmbedding.drugs)))
    all_drugs = set()
    for row in drugs_result.fetchall():
        for d in row[0].split(", "):
            if d.strip():
                all_drugs.add(d.strip())

    return {
        "total_embeddings": count,
        "unique_drugs": len(all_drugs),
        "drugs": sorted(all_drugs),
    }


@router.post("/rag/upload")
async def rag_upload(
    path: str,
    drugs: str = "",
    severity: str = "info",
    user: User = Depends(require_role(UserRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    """上传文档到知识库（PDF/MD/TXT/HTML/JSON）"""
    from app.rag.ingestion import ingest_document

    total = await ingest_document(db, path, drugs=drugs, severity=severity)
    await db.commit()
    return {"status": "ok", "chunks_ingested": total, "path": path}


@router.post("/rag/ingest-crawled")
async def rag_ingest_crawled(
    user: User = Depends(require_role(UserRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    """摄入爬虫产出的 data/drug_interactions.json"""
    from app.rag.ingestion import ingest_crawled_data

    try:
        total = await ingest_crawled_data(db)
        await db.commit()
        return {"status": "ok", "ingested": total}
    except FileNotFoundError:
        raise HTTPException(
            status_code=404,
            detail="数据文件不存在，请先运行 python -m app.crawler",
        )


@router.post("/rag/ingest-translated")
async def rag_ingest_translated(
    user: User = Depends(require_role(UserRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    """摄入翻译后的中文数据 data/drug_interactions_cn.json"""
    from app.rag.ingestion import ingest_crawled_data

    try:
        total = await ingest_crawled_data(db, "data/drug_interactions_cn.json")
        await db.commit()
        return {"status": "ok", "ingested": total}
    except FileNotFoundError:
        raise HTTPException(
            status_code=404,
            detail="翻译数据不存在，请先运行 python -m app.translator",
        )


@router.post("/rag/translate")
async def rag_translate(
    limit: int = 50,
    user: User = Depends(require_role(UserRole.ADMIN)),
):
    """触发 DeepSeek 翻译（异步后台执行）"""
    import asyncio
    from app.translator import translate_all

    asyncio.create_task(translate_all(limit=limit))
    return {
        "status": "started",
        "message": f"翻译任务已启动，将翻译前 {limit} 条",
    }


# ─── 通知 ───


@router.get("/notifications")
async def get_notifications(
    user: User = Depends(require_role(UserRole.ADMIN)),
):
    """获取待处理通知数（AI 驳回处方数）"""
    from app.main import redis as _redis

    if not _redis:
        return {"blocked_count": 0}
    count = await _redis.get("admin:blocked_count")
    return {"blocked_count": int(count) if count else 0}


@router.post("/notifications/ack")
async def ack_notifications(
    user: User = Depends(require_role(UserRole.ADMIN)),
):
    """清除通知计数"""
    from app.main import redis as _redis

    if _redis:
        await _redis.delete("admin:blocked_count")
    return {"status": "ok"}
