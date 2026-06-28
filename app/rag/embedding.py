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


_dense_load_failed = False


def _get_dense() -> SentenceTransformer | None:
    global _dense_model, _dense_load_failed
    if _dense_model is None and not _dense_load_failed:
        try:
            _dense_model = SentenceTransformer(DENSE_MODEL_PATH, local_files_only=True)
        except Exception:
            _dense_load_failed = True
            import logging

            logging.getLogger(__name__).warning(
                "BGE-M3 model not available, RAG disabled"
            )
    return _dense_model


def _get_reranker() -> CrossEncoder:
    global _reranker
    if _reranker is None:
        _reranker = CrossEncoder(RERANKER_MODEL_PATH, local_files_only=True)
    return _reranker


async def encode_dense(texts: list[str]) -> list[list[float]]:
    """将文本编码为稠密向量（1024-dim），归一化后适合余弦相似度"""
    import asyncio

    model = _get_dense()
    if model is None:
        raise RuntimeError("BGE-M3 model not available")
    embeddings = await asyncio.to_thread(
        model.encode,
        texts,
        normalize_embeddings=True,
        show_progress_bar=False,
    )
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

    import asyncio

    reranker = _get_reranker()
    pairs = [[query, doc] for doc in documents]
    # 扔进线程池——纯 CPU 计算
    scores = await asyncio.to_thread(reranker.predict, pairs)

    # 按分数降序排列
    ranked = sorted(
        zip(documents, scores, strict=True),
        key=lambda x: x[1],
        reverse=True,
    )
    return [{"text": doc, "score": float(score)} for doc, score in ranked[:top_k]]
