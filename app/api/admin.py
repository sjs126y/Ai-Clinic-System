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
from app.schemas.appointment import (
    CreateDepartmentRequest,
    CreateDoctorRequest,
    CreateScheduleRequest,
    UpdateDepartmentRequest,
)

router = APIRouter(prefix="/api/admin", tags=["管理端"])


@router.get("/stats")
async def get_stats(
    user: User = Depends(require_role(UserRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
):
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
    req: CreateDepartmentRequest,
    user: User = Depends(require_role(UserRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
):
    dept = Department(name=req.name, description=req.description)
    db.add(dept)
    await db.commit()
    await db.refresh(dept)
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
    return doctor


# ─── 排班管理 ───


@router.post("/schedules", status_code=201)
async def create_schedule(
    req: CreateScheduleRequest,
    user: User = Depends(require_role(UserRole.ADMIN)),
    db: AsyncSession = Depends(get_db),
):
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
    return sched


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
