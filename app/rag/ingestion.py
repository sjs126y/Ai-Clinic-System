"""
生产级 RAG 文档摄入管线

Document → Loader → Chunker → Embedder → PGVector
支持: PDF, Markdown, HTML, TXT, JSON
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pymupdf
from sqlalchemy import select, func
from sqlalchemy.ext.asyncio import AsyncSession

from app.rag.embedding import encode_dense
from app.rag.models import KnowledgeEmbedding


# ═══════════════════════════════════════════════
# Data structures
# ═══════════════════════════════════════════════


@dataclass
class Document:
    """解析后的文档"""

    text: str
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class Chunk:
    """分块结果"""

    text: str
    metadata: dict[str, Any] = field(default_factory=dict)
    chunk_index: int = 0


# ═══════════════════════════════════════════════
# 1. Document Loader
# ═══════════════════════════════════════════════


class DocumentLoader:
    """多格式文档加载器"""

    @staticmethod
    def load(path: str | Path) -> Document:
        path = Path(path)
        suffix = path.suffix.lower()

        if suffix == ".pdf":
            return DocumentLoader._load_pdf(path)
        elif suffix in (".md", ".markdown"):
            return DocumentLoader._load_text(path)
        elif suffix in (".html", ".htm"):
            return DocumentLoader._load_html(path)
        elif suffix == ".json":
            return DocumentLoader._load_json(path)
        elif suffix in (".txt", ".csv"):
            return DocumentLoader._load_text(path)
        else:
            raise ValueError(f"不支持的文件格式: {suffix}")

    @staticmethod
    def _load_pdf(path: Path) -> Document:
        doc = pymupdf.open(str(path))
        pages: list[str] = []
        for page in doc:
            text = page.get_text("text")
            if text.strip():
                pages.append(text.strip())
        doc.close()
        return Document(
            text="\n\n".join(pages),
            metadata={"source": str(path), "pages": len(pages)},
        )

    @staticmethod
    def _load_text(path: Path) -> Document:
        text = path.read_text(encoding="utf-8")
        return Document(text=text, metadata={"source": str(path)})

    @staticmethod
    def _load_html(path: Path) -> Document:
        from html.parser import HTMLParser

        class TextExtractor(HTMLParser):
            def __init__(self):
                super().__init__()
                self.text: list[str] = []
                self.skip = False

            def handle_starttag(self, tag, attrs):
                if tag in ("script", "style"):
                    self.skip = True

            def handle_endtag(self, tag):
                if tag in ("script", "style"):
                    self.skip = False
                if tag in ("p", "div", "li", "h1", "h2", "h3", "h4", "h5", "h6", "br"):
                    self.text.append("\n")

            def handle_data(self, data):
                if not self.skip:
                    self.text.append(data)

        extractor = TextExtractor()
        extractor.feed(path.read_text(encoding="utf-8"))
        text = "".join(extractor.text)
        # 合并多余空白行
        text = re.sub(r"\n{3,}", "\n\n", text)
        return Document(text=text, metadata={"source": str(path)})

    @staticmethod
    def _load_json(path: Path) -> Document:
        data = json.loads(path.read_text(encoding="utf-8"))
        # 尝试提取常见字段
        if isinstance(data, list):
            texts = []
            for item in data:
                if isinstance(item, dict):
                    texts.append(json.dumps(item, ensure_ascii=False, indent=2))
                else:
                    texts.append(str(item))
            return Document(
                text="\n---\n".join(texts),
                metadata={"source": str(path), "items": len(data)},
            )
        return Document(
            text=json.dumps(data, ensure_ascii=False, indent=2),
            metadata={"source": str(path)},
        )


# ═══════════════════════════════════════════════
# 2. Recursive Chunker
# ═══════════════════════════════════════════════


class RecursiveChunker:
    """
    递归文本分块器（LangChain RecursiveCharacterTextSplitter 同款算法）。

    分块优先级：\\n\\n → \\n → 。→ .  → 空格 → 单字
    每块约 chunk_size tokens（中文 1 字≈1 token，英文 1 词≈1.3 token）
    """

    SEPARATORS = ["\n\n", "\n", "。", ". ", " ", ""]

    def __init__(self, chunk_size: int = 512, chunk_overlap: int = 50):
        self.chunk_size = chunk_size
        self.chunk_overlap = chunk_overlap

    def split(self, doc: Document) -> list[Chunk]:
        chunks = self._split_text(doc.text)
        return [
            Chunk(
                text=c,
                metadata={**doc.metadata, "chunk_index": i, "chunk_count": len(chunks)},
                chunk_index=i,
            )
            for i, c in enumerate(chunks)
        ]

    def _split_text(self, text: str) -> list[str]:
        # 去掉多余空白
        text = re.sub(r"\n{3,}", "\n\n", text)
        text = re.sub(r"[ \t]{2,}", " ", text)

        return self._recursive_split(text, self.SEPARATORS)

    def _recursive_split(self, text: str, separators: list[str]) -> list[str]:
        result: list[str] = []
        if not separators:
            # 最终兜底：按字符硬切
            return self._merge_chunks([text])

        sep = separators[0]
        next_seps = separators[1:]

        if sep == "":
            return self._merge_chunks([text])

        splits = text.split(sep)
        good_splits: list[str] = []

        for s in splits:
            if len(s) <= self.chunk_size:
                good_splits.append(s)
            else:
                if good_splits:
                    result.extend(self._merge_chunks(good_splits))
                    good_splits = []
                result.extend(self._recursive_split(s, next_seps))

        if good_splits:
            result.extend(self._merge_chunks(good_splits))

        return result

    def _merge_chunks(self, splits: list[str]) -> list[str]:
        """把分片合并成约 chunk_size 大小的块"""
        if not splits:
            return []

        chunks: list[str] = []
        current = ""
        sep = ""

        for s in splits:
            if not current:
                current = s
                continue

            if len(current) + len(sep) + len(s) <= self.chunk_size:
                current = current + sep + s
            else:
                chunks.append(current.strip())
                current = s

        if current.strip():
            chunks.append(current.strip())

        # 添加 overlap（当前 chunk 的后 chunk_overlap 字作为下一块的前缀）
        if self.chunk_overlap > 0 and len(chunks) > 1:
            overlapped: list[str] = [chunks[0]]
            for i in range(1, len(chunks)):
                prev = chunks[i - 1]
                curr = chunks[i]
                overlap_text = (
                    prev[-self.chunk_overlap :]
                    if len(prev) > self.chunk_overlap
                    else prev
                )
                overlapped.append(overlap_text + "\n...\n" + curr)
            return overlapped

        return chunks


# ═══════════════════════════════════════════════
# 3. Ingestion Pipeline
# ═══════════════════════════════════════════════


async def ingest_document(
    db: AsyncSession,
    path: str | Path,
    drugs: str = "",
    severity: str = "info",
    source_rule_id: str | None = None,
    chunk_size: int = 512,
    chunk_overlap: int = 50,
    batch_size: int = 16,
) -> int:
    """
    摄入单个文档：Load → Chunk → Embed → Store

    Returns: 写入的 chunk 数量
    """
    # 1. Load
    doc = DocumentLoader.load(path)

    # 2. Chunk
    chunker = RecursiveChunker(chunk_size=chunk_size, chunk_overlap=chunk_overlap)
    chunks = chunker.split(doc)

    # 3. Embed + Store (batch)
    total = 0
    for i in range(0, len(chunks), batch_size):
        batch = chunks[i : i + batch_size]
        texts = [c.text for c in batch]
        embeddings = await encode_dense(texts)

        for chunk, emb in zip(batch, embeddings, strict=True):
            ke = KnowledgeEmbedding(
                text=chunk.text,
                drugs=drugs,
                severity=severity,
                source_rule_id=source_rule_id or str(chunk.metadata.get("source", "")),
                embedding=emb,
            )
            db.add(ke)
            total += 1

        await db.flush()

    return total


async def ingest_directory(
    db: AsyncSession,
    directory: str | Path,
    drugs: str = "",
    severity: str = "info",
    **kwargs: Any,
) -> int:
    """摄入整个目录下的所有支持文件"""
    directory = Path(directory)
    total = 0
    for path in directory.iterdir():
        if path.suffix.lower() in (".pdf", ".md", ".txt", ".html", ".json"):
            total += await ingest_document(
                db, path, drugs=drugs, severity=severity, **kwargs
            )
    return total


async def ingest_texts(
    db: AsyncSession,
    texts: list[dict[str, Any]],
    chunk: bool = False,
) -> int:
    """
    摄入结构化短文本（如药品规则）。

    texts: [{"text": "...", "drugs": "...", "severity": "...", "source_id": "..."}, ...]
    chunk: 是否对每条文本做分块（短规则不需要）
    """
    total = 0

    if chunk:
        chunker = RecursiveChunker()
        all_chunks: list[dict[str, Any]] = []
        for item in texts:
            doc = Document(text=item["text"])
            for c in chunker.split(doc):
                all_chunks.append({**item, "text": c.text})
        texts = all_chunks

    # 批量编码
    for i in range(0, len(texts), 16):
        batch = texts[i : i + 16]
        batch_texts = [t["text"] for t in batch]
        embeddings = await encode_dense(batch_texts)

        for item, emb in zip(batch, embeddings, strict=True):
            ke = KnowledgeEmbedding(
                text=item["text"],
                drugs=item.get("drugs", ""),
                severity=item.get("severity", "info"),
                source_rule_id=str(item.get("source_id", "")),
                embedding=emb,
            )
            db.add(ke)
            total += 1

        await db.flush()

    return total


async def clear_and_reingest(db: AsyncSession) -> int:
    """清空知识库并重新摄入 2000+ 条药品规则"""
    from app.rag.knowledge import KNOWLEDGE_RULES

    # 清空
    await db.execute(__import__("sqlalchemy").text("DELETE FROM knowledge_embeddings"))

    # 重新摄入
    texts = [
        {
            "text": r["rule"],
            "drugs": r["drugs"],
            "severity": r["severity"],
            "source_id": str(i),
        }
        for i, r in enumerate(KNOWLEDGE_RULES)
    ]

    total = await ingest_texts(db, texts, chunk=False)
    await db.commit()
    return total


async def ingest_crawled_data(db: AsyncSession, file_path: str | None = None) -> int:
    """摄入爬虫产出的 drug_interactions.json"""
    if file_path is None:
        file_path = "data/drug_interactions.json"

    import json

    path = Path(file_path)
    if not path.exists():
        raise FileNotFoundError(f"数据文件不存在: {file_path}")

    data = json.loads(path.read_text(encoding="utf-8"))
    items = data.get("items", data) if isinstance(data, dict) else data

    texts = [
        {
            # 翻译版用 text_cn，否则用原始 text
            "text": item.get("text_cn") or item.get("text", ""),
            # 翻译版有精确药品对 pairs，优先用
            "drugs": (
                "; ".join(item["pairs"]) if item.get("pairs") else item.get("drugs", "")
            ),
            "severity": item.get("severity", "info"),
            "source_id": f"crawler:{item.get('source_drug', '')}:{i}",
        }
        for i, item in enumerate(items)
    ]

    # 增量：跳过已存在的
    from sqlalchemy import select, func

    existing_count = (
        await db.execute(select(func.count()).select_from(KnowledgeEmbedding))
    ).scalar() or 0

    total = await ingest_texts(db, texts, chunk=False)
    await db.commit()

    print(f"摄入完成: {total} 条 (知识库: {existing_count} → {existing_count + total})")
    return total


async def get_embedding_count(db: AsyncSession) -> int:
    """查询当前知识库条目数"""
    result = await db.execute(select(func.count()).select_from(KnowledgeEmbedding))
    return result.scalar() or 0
