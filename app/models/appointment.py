from __future__ import annotations

import enum
from datetime import date, datetime
from typing import TYPE_CHECKING

from sqlalchemy import JSON, Date, DateTime, Enum, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

if TYPE_CHECKING:
    from app.models.user import User
    from app.models.doctor import Doctor
    from app.models.department import Department
    from app.models.visit_record import VisitRecord

from app.database import Base


class AppointmentStatus(str, enum.Enum):
    PENDING = "PENDING"  # 待支付
    TRIAGE = "TRIAGE"  # AI 预问诊中
    CONFIRMED = "CONFIRMED"  # 已预约
    IN_CONSULTATION = "IN_CONSULTATION"  # 就诊中
    PRESCRIPTION_REVIEW = "PRESCRIPTION_REVIEW"  # AI 处方审核中
    DISPENSING = "DISPENSING"  # 开药中
    DISPENSED = "DISPENSED"  # 已取药
    RECOVERY = "RECOVERY"  # AI 康复指导
    CANCELLED = "CANCELLED"  # 已取消


# 合法状态迁移
TRANSITIONS: dict[AppointmentStatus, list[AppointmentStatus]] = {
    AppointmentStatus.PENDING: [AppointmentStatus.TRIAGE, AppointmentStatus.CONFIRMED],
    AppointmentStatus.TRIAGE: [AppointmentStatus.CONFIRMED],
    AppointmentStatus.CONFIRMED: [AppointmentStatus.IN_CONSULTATION],
    AppointmentStatus.IN_CONSULTATION: [AppointmentStatus.PRESCRIPTION_REVIEW],
    AppointmentStatus.PRESCRIPTION_REVIEW: [AppointmentStatus.DISPENSING],
    AppointmentStatus.DISPENSING: [AppointmentStatus.DISPENSED],
    AppointmentStatus.DISPENSED: [AppointmentStatus.RECOVERY],
}


class Appointment(Base):
    __tablename__ = "appointments"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    patient_id: Mapped[int] = mapped_column(
        ForeignKey("users.id"), nullable=False, index=True
    )
    doctor_id: Mapped[int | None] = mapped_column(ForeignKey("doctors.id"))
    department_id: Mapped[int | None] = mapped_column(ForeignKey("departments.id"))
    scheduled_date: Mapped[date | None] = mapped_column(Date)
    period: Mapped[str | None] = mapped_column(String(10))  # AM / PM
    status: Mapped[AppointmentStatus] = mapped_column(
        Enum(AppointmentStatus), default=AppointmentStatus.PENDING
    )
    triage_result: Mapped[dict | None] = mapped_column(JSON)  # AI 预问诊结论
    block_count: Mapped[int] = mapped_column(Integer, default=0)  # 处方驳回次数
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    patient: Mapped["User"] = relationship("User", foreign_keys=[patient_id])  # noqa: F821
    doctor: Mapped["Doctor | None"] = relationship("Doctor", foreign_keys=[doctor_id])  # noqa: F821
    department: Mapped["Department | None"] = relationship("Department")  # noqa: F821
    prescription: Mapped["Prescription | None"] = relationship(  # noqa: F821
        "Prescription", back_populates="appointment", uselist=False
    )
    visit_record: Mapped["VisitRecord | None"] = relationship(  # noqa: F821
        "VisitRecord", uselist=False
    )

    def can_transition_to(self, target: AppointmentStatus) -> bool:
        return target in TRANSITIONS.get(self.status, [])
