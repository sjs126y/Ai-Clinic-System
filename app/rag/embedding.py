"""
BGE-M3 嵌入模型 + bge-reranker 重排序

启动时懒加载，首次调用自动下载模型（~2GB dense + ~1GB reranker）
"""

from __future__ import annotations

from typing import Any

from sentence_transformers import SentenceTransformer, CrossEncoder


_dense_model: SentenceTransformer | None = None
_reranker: CrossEncoder | None = None

DENSE_MODEL_PATH = "./models/bge-m3"
RERANKER_MODEL_PATH = "./models/bge-reranker-v2-m3"


def _get_dense() -> SentenceTransformer:
    global _dense_model
    if _dense_model is None:
        _dense_model = SentenceTransformer(DENSE_MODEL_PATH, local_files_only=True)
    return _dense_model


def _get_reranker() -> CrossEncoder:
    global _reranker
    if _reranker is None:
        _reranker = CrossEncoder(RERANKER_MODEL_PATH, local_files_only=True)
    return _reranker


async def encode_dense(texts: list[str]) -> list[list[float]]:
    """将文本编码为稠密向量（1024-dim），归一化后适合余弦相似度"""
    model = _get_dense()
    # 同步调用：sentence-transformers encode 很快（<1s），
    # 用 asyncio.to_thread 会丢失 SQLAlchemy greenlet 上下文导致 MissingGreenlet
    embeddings = model.encode(texts, normalize_embeddings=True, show_progress_bar=False)
    return [e.tolist() for e in embeddings]


async def rerank(
    query: str,
    documents: list[str],
    top_k: int = 5,
) -> list[dict[str, Any]]:
    """
    Cross-Encoder 精排。
    对粗筛结果逐对计算 query-doc 相关性分数，取 top_k。
    """
    if not documents:
        return []

    reranker = _get_reranker()
    pairs = [[query, doc] for doc in documents]
    # 同步调用：避免 asyncio.to_thread 丢失 SQLAlchemy greenlet 上下文
    scores = reranker.predict(pairs)

    # 按分数降序排列
    ranked = sorted(
        zip(documents, scores, strict=True),
        key=lambda x: x[1],
        reverse=True,
    )
    return [{"text": doc, "score": float(score)} for doc, score in ranked[:top_k]]
