from __future__ import annotations

from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, Float, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

if TYPE_CHECKING:
    from app.models.prescription import Prescription

from app.database import Base


class AgentScore(Base):
    """辩论互评记录：每次辩论后 A 和 B 互相评分"""

    __tablename__ = "agent_scores"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    prescription_id: Mapped[int] = mapped_column(
        ForeignKey("prescriptions.id"), nullable=False
    )
    agent_role: Mapped[str] = mapped_column(String(10), nullable=False)  # "A" or "B"
    hit_rate: Mapped[float] = mapped_column(Float, nullable=False)  # 命中率 0-1
    miss_rate: Mapped[float] = mapped_column(Float, nullable=False)  # 遗漏率 0-1
    target_agent: Mapped[str | None] = mapped_column(String(10))  # 被评价的 Agent
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    prescription: Mapped["Prescription"] = relationship(
        "Prescription", back_populates="agent_scores"
    )  # noqa: F821
