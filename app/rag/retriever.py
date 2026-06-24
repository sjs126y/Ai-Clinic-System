"""向量检索（先 mock，后续接入 BGE-M3 + PGVector）"""

from __future__ import annotations

import re
from typing import Any

from app.rag.knowledge import KNOWLEDGE_RULES


async def retrieve(drug_names: list[str], top_k: int = 5) -> list[dict[str, Any]]:
    """
    根据药品名列表检索相关相互作用规则。
    当前 mock 实现：关键词匹配 + 返回前 top_k 条。
    后续替换为 PGVector 语义检索。
    """
    results: list[dict[str, Any]] = []
    for drug in drug_names:
        for rule in KNOWLEDGE_RULES:
            if drug in rule["drugs"]:
                results.append(rule)

    # 去重
    seen = set()
    unique: list[dict[str, Any]] = []
    for r in results:
        key = r["drugs"] + r["rule"]
        if key not in seen:
            seen.add(key)
            unique.append(r)

    return unique[:top_k] if top_k else unique


async def retrieve_by_query(query: str, top_k: int = 5) -> list[dict[str, Any]]:
    """
    根据查询文本检索相关知识。
    当前 mock：用正则从 query 中提取药品名，然后关键词匹配。
    """
    matched_drugs: list[str] = []
    all_drugs = set()
    for rule in KNOWLEDGE_RULES:
        for drug in rule["drugs"].split(", "):
            all_drugs.add(drug.strip())

    for drug in all_drugs:
        if re.search(re.escape(drug), query, re.IGNORECASE):
            matched_drugs.append(drug)

    return await retrieve(matched_drugs, top_k)
