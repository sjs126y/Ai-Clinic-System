"""PGVector 知识嵌入表"""

from __future__ import annotations

from datetime import datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import DateTime, String, Text, func, Index
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base

EMBEDDING_DIM = 1024  # BGE-M3 dense dimension


class KnowledgeEmbedding(Base):
    __tablename__ = "knowledge_embeddings"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    drugs: Mapped[str] = mapped_column(String(500))  # 涉及的药品，逗号分隔，用于BM25
    severity: Mapped[str] = mapped_column(String(20))  # 严重程度
    source_rule_id: Mapped[str | None] = mapped_column(String(100))  # 来源规则ID
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_DIM))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


# HNSW 索引：近似最近邻搜索，比全表扫快 100x，召回率 >99%
Index(
    "idx_knowledge_embedding_hnsw",
    KnowledgeEmbedding.embedding,
    postgresql_using="hnsw",
    postgresql_with={"m": 16, "ef_construction": 200},
    postgresql_ops={"embedding": "vector_cosine_ops"},
)
