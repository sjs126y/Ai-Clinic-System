from __future__ import annotations

import enum
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import JSON, DateTime, Enum, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

if TYPE_CHECKING:
    from app.models.appointment import Appointment
    from app.models.agent_score import AgentScore

from app.database import Base


class ReviewOutcome(str, enum.Enum):
    NORMAL = "NORMAL"  # ≥8 分，放行
    WARNING = "WARNING"  # 4-7 分，警告但可继续
    BLOCK = "BLOCK"  # ≤3 分，强制驳回


class Prescription(Base):
    __tablename__ = "prescriptions"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    appointment_id: Mapped[int] = mapped_column(
        ForeignKey("appointments.id"), unique=True, nullable=False
    )
    doctor_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    patient_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    review_outcome: Mapped[ReviewOutcome | None] = mapped_column(Enum(ReviewOutcome))
    review_detail: Mapped[dict | None] = mapped_column(JSON)  # AI 审核完整结果
    review_score: Mapped[float | None] = mapped_column()  # 裁判官综合评分
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    appointment: Mapped["Appointment"] = relationship(
        "Appointment", back_populates="prescription"
    )  # noqa: F821
    items: Mapped[list[PrescriptionItem]] = relationship(
        "PrescriptionItem", back_populates="prescription", cascade="all, delete-orphan"
    )
    agent_scores: Mapped[list[AgentScore]] = relationship(  # noqa: F821
        "AgentScore", back_populates="prescription", cascade="all, delete-orphan"
    )


class PrescriptionItem(Base):
    __tablename__ = "prescription_items"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    prescription_id: Mapped[int] = mapped_column(
        ForeignKey("prescriptions.id"), nullable=False
    )
    drug_name: Mapped[str] = mapped_column(String(200), nullable=False)
    dosage: Mapped[str] = mapped_column(String(100), nullable=False)  # 如 "500mg"
    frequency: Mapped[str] = mapped_column(
        String(100), nullable=False
    )  # 如 "tid" / "每日三次"
    duration: Mapped[str | None] = mapped_column(String(100))  # 如 "7天"
    type: Mapped[str] = mapped_column(String(20), default="drug", server_default="drug")
    extra: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    prescription: Mapped["Prescription"] = relationship(
        "Prescription", back_populates="items"
    )
