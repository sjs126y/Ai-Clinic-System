"""药品基础表 — 医生开处方时从药品库搜索选择"""

from __future__ import annotations

from sqlalchemy import String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Medicine(Base):
    __tablename__ = "medicines"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(String(200), unique=True, nullable=False)
    category: Mapped[str] = mapped_column(
        String(50), nullable=False, default="其他"
    )  # 抗生素 / 心血管 / 神经系统 / 消化系统 / ...
    common_dosage: Mapped[str] = mapped_column(
        String(100), nullable=False, default=""
    )  # 常用剂量，如 "500mg"
    common_frequency: Mapped[str] = mapped_column(
        String(100), nullable=False, default=""
    )  # 常用频次，如 "每日3次"
    price: Mapped[int] = mapped_column(default=500, nullable=False)  # 单位：分
    description: Mapped[str | None] = mapped_column(Text)
