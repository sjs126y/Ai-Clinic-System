"""支付 API — 创建支付 + 模拟回调 + 查询"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import joinedload

from app.auth import get_current_user
from app.database import get_db
from app.models.user import User
from app.models.appointment import Appointment, AppointmentStatus
from app.models.payment import Payment, PaymentStatus, PaymentType
from app.models.prescription import Prescription
from app.payment_gateway import (
    REGISTRATION_FEE,
    calc_medicine_fee,
    create_payment_order,
    verify_callback,
)
from app.schemas.payment import CallbackRequest, CreatePaymentRequest, PaymentOut

router = APIRouter(
    prefix="/api/payment",
    tags=["支付"],
    responses={401: {"description": "未登录"}},
)


@router.post("/create", response_model=PaymentOut, status_code=201)
async def create_payment(
    req: CreatePaymentRequest,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """创建支付单，返回支付信息（含模拟收银台 URL）"""
    # 查预约
    appt = (
        (
            await db.execute(
                select(Appointment)
                .options(
                    joinedload(Appointment.prescription).joinedload(Prescription.items)
                )
                .where(Appointment.id == req.appointment_id)
            )
        )
        .unique()
        .scalar_one_or_none()
    )
    if not appt:
        raise HTTPException(status_code=404, detail="预约不存在")
    if appt.patient_id != user.id:
        raise HTTPException(status_code=403, detail="无权操作")

    # 确定金额和类型
    if req.type == "registration":
        amount = REGISTRATION_FEE
        ptype = PaymentType.REGISTRATION
        subject = f"挂号费 - {appt.department_id}科"
    elif req.type == "medicine":
        if not appt.prescription or not appt.prescription.items:
            raise HTTPException(status_code=400, detail="暂无处方，无法计算药费")
        items = [
            {"type": i.type, "drug_name": i.drug_name} for i in appt.prescription.items
        ]
        amount = await calc_medicine_fee(items)
        ptype = PaymentType.MEDICINE
        subject = f"药费 - {len(items)}项"
    else:
        raise HTTPException(
            status_code=400, detail="type 必须是 registration 或 medicine"
        )

    # 防重复：同一预约+类型已有未完成/已支付单（失败/退款可重试）
    existing = await db.execute(
        select(Payment).where(
            Payment.appointment_id == req.appointment_id,
            Payment.type == ptype,
            Payment.status.in_(
                (PaymentStatus.PENDING, PaymentStatus.PAID)
            ),
        )
    )
    if existing.scalar_one_or_none():
        raise HTTPException(
            status_code=409, detail="该费用已存在支付单，请勿重复创建"
        )

    # 创建支付记录
    payment = Payment(
        appointment_id=req.appointment_id,
        patient_id=user.id,
        type=ptype,
        amount=amount,
        status=PaymentStatus.PENDING,
    )
    db.add(payment)
    await db.flush()

    # 生成支付单号
    order = create_payment_order(payment.id, amount, subject)
    payment.trade_no = order["trade_no"]
    await db.commit()
    await db.refresh(payment)

    # 把 pay_url 附在返回里
    result = PaymentOut.model_validate(payment)
    result.pay_url = order["pay_url"]
    return result


@router.post("/callback")
async def payment_callback(
    req: CallbackRequest,
    db: AsyncSession = Depends(get_db),
):
    """支付回调（将来支付宝异步通知到此端点，现在前端模拟调）"""
    if not verify_callback(req.trade_no, req.amount):
        raise HTTPException(status_code=400, detail="签名验证失败")

    payment = (
        await db.execute(select(Payment).where(Payment.trade_no == req.trade_no))
    ).scalar_one_or_none()
    if not payment:
        raise HTTPException(status_code=404, detail="支付单不存在")

    # 幂等：已支付直接返回
    if payment.status == PaymentStatus.PAID:
        return {"status": "ok", "message": "已支付", "payment_id": payment.id}

    if req.status == "success":
        payment.status = PaymentStatus.PAID
        from datetime import datetime as dt

        payment.paid_at = dt.now()

        # 挂号费支付成功 → 推送状态到 CONFIRMED
        if payment.type == PaymentType.REGISTRATION:
            appt = await db.execute(
                select(Appointment).where(Appointment.id == payment.appointment_id)
            )
            appt_obj = appt.scalar_one_or_none()
            if appt_obj and appt_obj.status == AppointmentStatus.PENDING:
                appt_obj.status = AppointmentStatus.CONFIRMED

        # 药费支付成功 → 推送状态到 DISPENSED
        if payment.type == PaymentType.MEDICINE:
            appt = await db.execute(
                select(Appointment)
                .options(joinedload(Appointment.prescription))
                .where(Appointment.id == payment.appointment_id)
            )
            appt_obj = appt.unique().scalar_one_or_none()
            if appt_obj and appt_obj.status == AppointmentStatus.DISPENSING:
                appt_obj.status = AppointmentStatus.DISPENSED
                # 触发康复指导
                if appt_obj.prescription:
                    from app.tasks.review_tasks import generate_recovery

                    generate_recovery.delay(
                        appointment_id=appt_obj.id,
                        prescription_id=appt_obj.prescription.id,
                    )
    else:
        payment.status = PaymentStatus.FAILED

    await db.commit()
    return {"status": "ok", "message": "回调处理完成", "payment_id": payment.id}


@router.get("/{payment_id}", response_model=PaymentOut)
async def get_payment(
    payment_id: int,
    user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
):
    """查询支付状态（轮询用）"""
    payment = (
        await db.execute(select(Payment).where(Payment.id == payment_id))
    ).scalar_one_or_none()
    if not payment:
        raise HTTPException(status_code=404, detail="支付单不存在")
    if payment.patient_id != user.id:
        raise HTTPException(status_code=403, detail="无权查看")
    return payment
