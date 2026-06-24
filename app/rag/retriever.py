"""
生产级 RAG 检索管线

Query → Rewrite → Dense(BGE-M3) + Sparse(BM25) → RRF 融合 → Reranker → top-k
"""

from __future__ import annotations

from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.rag.embedding import encode_dense, rerank
from app.rag.knowledge import KNOWLEDGE_RULES

RRF_K = 60  # Reciprocal Rank Fusion 常数


# ─── Query Rewrite ───


async def rewrite_query(original: str) -> str:
    """
    用 LLM 将口语化查询重写成检索友好形式。
    例如 "这药能吃吗" → "阿莫西林 华法林 药物相互作用 安全性"
    如果 LLM 不可用，返回原始查询。
    """
    try:
        from app.agents.client import chat_completion

        prompt = """将以下患者或医生的问题重写为药品相互作用检索查询。
只输出重写后的查询文本，不要解释。
如果原始问题已经足够清晰，直接返回原问题。

原始问题：{query}""".format(query=original)

        resp = await chat_completion(
            messages=[
                {"role": "system", "content": prompt},
                {"role": "user", "content": original},
            ],
            temperature=0.1,
            max_tokens=256,
        )
        rewritten = resp["choices"][0]["message"]["content"].strip()
        return rewritten if rewritten else original
    except Exception:
        return original


# ─── Dense Retrieval ───


async def dense_search(
    db: AsyncSession,
    query_vec: list[float],
    top_k: int = 10,
) -> list[dict[str, Any]]:
    """BGE-M3 稠密向量 → PGVector 余弦相似度搜索"""
    # PGVector cosine distance: embedding <=> query_vec
    sql = text("""
        SELECT id, text, drugs, severity,
               1 - (embedding <=> :query_vec) AS similarity
        FROM knowledge_embeddings
        ORDER BY embedding <=> :query_vec
        LIMIT :top_k
    """)
    # asyncpg 不认识 Python list，需要转成 PGVector 兼容的字符串格式
    vec_str = "[" + ",".join(f"{v:.8f}" for v in query_vec) + "]"
    result = await db.execute(
        sql,
        {"query_vec": vec_str, "top_k": top_k},
    )
    rows = result.fetchall()
    return [
        {
            "id": r[0],
            "text": r[1],
            "drugs": r[2],
            "severity": r[3],
            "score": float(r[4]),
        }
        for r in rows
    ]


# ─── Sparse Retrieval (BM25 via PG full-text search) ───


async def sparse_search(
    db: AsyncSession,
    query: str,
    top_k: int = 10,
) -> list[dict[str, Any]]:
    """PostgreSQL 全文检索（BM25 替代，适用于小规模知识库）"""
    # 将 query 拆成 tsquery 词项
    sql = text("""
        SELECT id, text, drugs, severity,
               ts_rank(
                   to_tsvector('simple', text || ' ' || drugs),
                   plainto_tsquery('simple', :query)
               ) AS rank
        FROM knowledge_embeddings
        WHERE to_tsvector('simple', text || ' ' || drugs)
              @@ plainto_tsquery('simple', :query)
        ORDER BY rank DESC
        LIMIT :top_k
    """)
    result = await db.execute(sql, {"query": query, "top_k": top_k})
    rows = result.fetchall()
    return [
        {
            "id": r[0],
            "text": r[1],
            "drugs": r[2],
            "severity": r[3],
            "score": float(r[4]),
        }
        for r in rows
    ]


# ─── RRF 融合 ───


def reciprocal_rank_fusion(
    dense_results: list[dict],
    sparse_results: list[dict],
    k: int = RRF_K,
) -> list[dict]:
    """融合两路检索结果，按 RRF 分数降序"""
    scores: dict[int, float] = {}
    doc_map: dict[int, dict] = {}

    for rank, doc in enumerate(dense_results):
        doc_id = doc["id"]
        scores[doc_id] = scores.get(doc_id, 0) + 1.0 / (k + rank + 1)
        doc_map[doc_id] = doc

    for rank, doc in enumerate(sparse_results):
        doc_id = doc["id"]
        scores[doc_id] = scores.get(doc_id, 0) + 1.0 / (k + rank + 1)
        doc_map[doc_id] = doc

    ranked = sorted(scores.items(), key=lambda x: x[1], reverse=True)
    return [
        {**doc_map[doc_id], "rrf_score": round(score, 4)} for doc_id, score in ranked
    ]


# ─── Fallback: keyword match ───


def _keyword_fallback(drug_names: list[str], top_k: int = 5) -> list[dict[str, Any]]:
    """关键词回退：当 PGVector 表为空时使用"""
    results: list[dict[str, Any]] = []
    seen: set[str] = set()
    for drug in drug_names:
        for rule in KNOWLEDGE_RULES:
            if drug in rule["drugs"]:
                key = rule["drugs"] + rule["rule"]
                if key not in seen:
                    seen.add(key)
                    results.append(
                        {
                            "text": rule["rule"],
                            "drugs": rule["drugs"],
                            "severity": rule["severity"],
                            "score": 1.0,
                        }
                    )
    return results[:top_k]


# ─── Main API ───


async def retrieve(
    db: AsyncSession,
    query: str,
    top_k: int = 5,
    use_rewrite: bool = True,
    use_rerank: bool = True,
    dense_top_k: int = 15,
    sparse_top_k: int = 10,
) -> list[dict[str, Any]]:
    """
    完整检索管线。

    Args:
        db: 数据库会话
        query: 原始查询（如 "阿莫西林 华法林 相互作用"）
        top_k: 最终返回条数
        use_rewrite: 是否启用 Query Rewrite
        use_rerank: 是否启用 Cross-Encoder 重排序
        dense_top_k: 稠密检索召回数
        sparse_top_k: 稀疏检索召回数

    Returns:
        [{text, drugs, severity, score}, ...]
    """
    # 1. Query Rewrite
    search_query = await rewrite_query(query) if use_rewrite else query

    # 2. 检查表是否为空（回退到关键词）
    check = await db.execute(text("SELECT COUNT(*) FROM knowledge_embeddings"))
    count = check.scalar()
    if count == 0:
        matched_drugs: list[str] = []
        for rule in KNOWLEDGE_RULES:
            for drug in rule["drugs"].split(", "):
                matched_drugs.append(drug.strip())
        return _keyword_fallback(list(set(matched_drugs)), top_k)

    # 3. Dense 检索
    query_vecs = await encode_dense([search_query])
    dense_results = await dense_search(db, query_vecs[0], dense_top_k)

    # 4. Sparse 检索
    sparse_results = await sparse_search(db, search_query, sparse_top_k)

    # 5. RRF 融合
    fused = reciprocal_rank_fusion(dense_results, sparse_results)

    # 6. Reranker 精排
    if use_rerank and fused:
        docs = [d["text"] for d in fused[:10]]  # 取 top-10 送 reranker
        reranked = await rerank(search_query, docs, top_k)
        # 重建完整结果
        text_to_doc = {d["text"]: d for d in fused}
        final: list[dict[str, Any]] = []
        for r in reranked:
            if r["text"] in text_to_doc:
                doc = text_to_doc[r["text"]]
                final.append({**doc, "score": r["score"]})
        return final[:top_k]

    return fused[:top_k]


# ─── 兼容旧接口（RAG 检索的入口，医生端调用）───


async def retrieve_by_drugs(
    db: AsyncSession,
    drug_names: list[str],
    top_k: int = 5,
) -> list[dict[str, Any]]:
    """根据药品名列表检索相关知识"""
    query = " ".join(drug_names) + " 药物相互作用"
    return await retrieve(db, query, top_k=top_k)
