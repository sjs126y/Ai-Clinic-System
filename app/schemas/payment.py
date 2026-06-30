from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class CreatePaymentRequest(BaseModel):
    appointment_id: int
    type: str  # registration / medicine


class PaymentOut(BaseModel):
    id: int
    appointment_id: int
    patient_id: int
    type: str
    amount: int  # 分
    status: str
    trade_no: str | None = None
    pay_url: str | None = None
    paid_at: datetime | None = None
    created_at: datetime | None = None

    model_config = {"from_attributes": True}


class CallbackRequest(BaseModel):
    trade_no: str
    status: str = "success"  # success / fail
    amount: int | None = None  # 分，用于校验
