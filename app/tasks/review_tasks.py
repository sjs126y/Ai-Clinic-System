"""Celery 任务：AI 处方审核 + 康复指导"""

from __future__ import annotations

import asyncio
import logging

from app.celery_app import celery as app
from app.database import async_session, engine

_log = logging.getLogger(__name__)


@app.task(bind=True, name="review.prescription", max_retries=3, default_retry_delay=10)
def run_ai_review(self, prescription_id: int):
    """异步执行 AI 处方审核（Celery 任务）"""
    from app.models.prescription import Prescription, ReviewOutcome
    from app.models.user import User
    from app.models.appointment import Appointment, AppointmentStatus
    from app.models.agent_score import AgentScore
    from app.agents.review import current_review_strategy
    from sqlalchemy import select
    from sqlalchemy.orm import joinedload

    async def _run():
        await engine.dispose()  # clear stale asyncpg connections
        async with async_session() as db:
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
                _log.warning("Prescription %d not found", prescription_id)
                return

            patient = (
                await db.execute(select(User).where(User.id == pres.patient_id))
            ).scalar_one_or_none()
            patient_info = patient.profile_json or {} if patient else {}

            # RAG 检索（仅 drug/infusion 类型）
            # BGE-M3 在 Windows 上可能 segfault，跳过不影响审核核心逻辑
            drug_names = [
                i.drug_name for i in pres.items if i.type in ("drug", "infusion")
            ]
            rag_context = []
            if drug_names:
                try:
                    from app.rag.retriever import retrieve_by_drugs

                    rag_context = await retrieve_by_drugs(db, drug_names, top_k=5)
                except Exception:
                    pass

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
                _log.exception("AI review failed for %d: %s", prescription_id, exc)
                pres.review_outcome = None
                pres.review_detail = {
                    "error": f"AI review failed: {exc}",
                    "status": "pending_review",
                }
                await db.commit()
                return

            pres.review_outcome = ReviewOutcome(result["outcome"])
            pres.review_score = float(result["safety_score"])
            # 如果是重审（之前有驳回记录），保留历史审核数据
            old_detail = pres.review_detail or {}
            if old_detail.get("previous_outcome"):
                result["previous_outcome"] = old_detail.get("previous_outcome")
                result["previous_score"] = old_detail.get("previous_score")
                # 保留第一轮的 a/b/c 结论（用前缀标记）
                if old_detail.get("a_conclusion"):
                    result["history_a_conclusion"] = old_detail.get("a_conclusion")
                if old_detail.get("b_conclusion"):
                    result["history_b_conclusion"] = old_detail.get("b_conclusion")
                if old_detail.get("c_conclusion"):
                    result["history_c_conclusion"] = old_detail.get("c_conclusion")
                if old_detail.get("agent_scores"):
                    result["history_agent_scores"] = old_detail.get("agent_scores")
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
                    # 通知管理端 — Redis 计数器
                    try:
                        import app.main as _m

                        if _m.redis:
                            await _m.redis.incr("admin:blocked_count")
                    except Exception:
                        pass
                else:
                    appt.status = AppointmentStatus.DISPENSING

            for score_data in result.get("agent_scores", []):
                s = score_data["score"]
                db.add(
                    AgentScore(
                        prescription_id=prescription_id,
                        agent_role=score_data["agent_role"],
                        hit_rate=float(s.get("hit_rate", 0)),
                        miss_rate=float(s.get("miss_rate", 0)),
                    )
                )

            await db.commit()
            _log.info(
                "Review done for %d: %s score=%s",
                prescription_id,
                result["outcome"],
                result["safety_score"],
            )

    try:
        asyncio.run(_run())
    except Exception as exc:
        _log.exception("Review task failed for %d: %s", prescription_id, exc)


async def _run_review_async(prescription_id: int):
    """后台异步执行 AI 审核（替代 Celery，Windows 兼容）"""
    # 内联 _run() 避免闭包引用问题
    from app.models.prescription import Prescription, ReviewOutcome
    from app.models.user import User
    from app.models.appointment import Appointment, AppointmentStatus
    from app.models.agent_score import AgentScore
    from app.agents.review import current_review_strategy
    from sqlalchemy import select
    from sqlalchemy.orm import joinedload

    async with async_session() as db:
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
            _log.warning("Prescription %d not found", prescription_id)
            return

        patient = (
            await db.execute(select(User).where(User.id == pres.patient_id))
        ).scalar_one_or_none()
        patient_info = patient.profile_json or {} if patient else {}

        drug_names = [i.drug_name for i in pres.items if i.type in ("drug", "infusion")]
        rag_context = []
        if drug_names:
            try:
                from app.rag.retriever import retrieve_by_drugs

                rag_context = await retrieve_by_drugs(db, drug_names, top_k=5)
            except Exception:
                pass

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
            _log.exception("AI review failed for %d: %s", prescription_id, exc)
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
                try:
                    import app.main as _m

                    if _m.redis:
                        await _m.redis.incr("admin:blocked_count")
                except Exception:
                    pass
            else:
                appt.status = AppointmentStatus.DISPENSING

        for score_data in result.get("agent_scores", []):
            s = score_data["score"]
            db.add(
                AgentScore(
                    prescription_id=prescription_id,
                    agent_role=score_data["agent_role"],
                    hit_rate=float(s.get("hit_rate", 0)),
                    miss_rate=float(s.get("miss_rate", 0)),
                )
            )

        await db.commit()
        _log.info(
            "Review done for %d: %s score=%s",
            prescription_id,
            result["outcome"],
            result["safety_score"],
        )
        raise self.retry(exc=exc)


@app.task(bind=True, name="recovery.generate", max_retries=2, default_retry_delay=30)
def generate_recovery(self, appointment_id: int, prescription_id: int):
    """异步生成 AI 康复指导（Celery 任务）"""
    from app.models.prescription import Prescription
    from app.models.user import User
    from app.models.appointment import Appointment, AppointmentStatus
    from app.agents.recovery import generate_recovery_guidance
    from sqlalchemy import select
    from sqlalchemy.orm import joinedload

    async def _run():
        await engine.dispose()  # clear stale asyncpg connections
        async with async_session() as db:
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
                appt.triage_result = (appt.triage_result or {}) | {
                    "recovery_guidance": guidance
                }

            await db.commit()
            _log.info("Recovery guidance generated for appointment %d", appointment_id)

    try:
        asyncio.run(_run())
    except Exception as exc:
        _log.exception("Recovery generation failed for %d: %s", appointment_id, exc)
        raise self.retry(exc=exc)
