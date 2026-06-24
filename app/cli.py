"""CLI 工具：种子数据 + RAG 摄入"""

from __future__ import annotations

import asyncio


async def _seed():
    from app.database import async_session
    from app.seed import seed

    async with async_session() as db:
        await seed(db)


async def _reingest():
    from app.database import async_session
    from app.rag.ingestion import clear_and_reingest, get_embedding_count

    async with async_session() as db:
        count = await get_embedding_count(db)
        print(f"当前知识库: {count} 条")
        total = await clear_and_reingest(db)
        print(f"重建完成: {total} 条")


def seed():
    asyncio.run(_seed())


def reingest():
    asyncio.run(_reingest())


async def _crawl():
    from app.crawler import crawl_all, save_results, print_stats

    print("开始爬取 OpenFDA...")
    interactions = await crawl_all(limit_per_drug=5)
    if interactions:
        await save_results(interactions)
        print_stats(interactions)
        # 自动摄入
        from app.database import async_session
        from app.rag.ingestion import ingest_crawled_data

        async with async_session() as db:
            total = await ingest_crawled_data(db)
            print(f"已摄入 {total} 条到知识库")


def crawl():
    asyncio.run(_crawl())


async def _translate():
    from app.translator import translate_all

    await translate_all()
    # 自动摄入中文版
    from app.database import async_session
    from app.rag.ingestion import ingest_crawled_data

    async with async_session() as db:
        total = await ingest_crawled_data(db, "data/drug_interactions_cn.json")
        print(f"已摄入 {total} 条中文翻译到知识库")


def translate():
    asyncio.run(_translate())


async def _pipeline():
    """一键：爬取 → 翻译 → 摄入"""
    await _crawl()
    print("\n" + "=" * 50 + "\n")
    await _translate()
    print("\n完成！知识库已更新。")


def pipeline():
    asyncio.run(_pipeline())
