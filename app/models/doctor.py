from __future__ import annotations

from typing import TYPE_CHECKING

from sqlalchemy import JSON, Float, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

if TYPE_CHECKING:
    from app.models.user import User
    from app.models.department import Department

from app.database import Base


class Doctor(Base):
    __tablename__ = "doctors"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id"), unique=True, nullable=False
    )
    department_id: Mapped[int] = mapped_column(
        ForeignKey("departments.id"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(100))  # 职称: 主任医师, 副主任医师...
    specialty: Mapped[str | None] = mapped_column(Text)  # 擅长领域
    license_no: Mapped[str | None] = mapped_column(String(50))  # 执业证号
    rating_avg: Mapped[float] = mapped_column(Float, default=0.0)  # 隐藏分，患者不可见
    tags: Mapped[dict | None] = mapped_column(
        JSON
    )  # ["儿科", "慢性病", "中医"] 预留扩展

    user: Mapped["User"] = relationship("User", back_populates="doctor")  # noqa: F821
    department: Mapped["Department"] = relationship(
        "Department", back_populates="doctors"
    )  # noqa: F821
    schedules: Mapped[list] = relationship("Schedule", back_populates="doctor")
