"""
DeepSeek 翻译脚本：英文药品相互作用 → 结构化中文

输入: data/drug_interactions.json (867 条 OpenFDA)
输出: data/drug_interactions_cn.json
"""

from __future__ import annotations

import asyncio
import json
import time
from pathlib import Path
from typing import Any

from app.agents.client import chat_completion, parse_llm_json

TRANSLATE_PROMPT = """你是药理学翻译专家。将以下英文药品相互作用文本翻译成中文，并提取精确的药品对。

## 输入
英文文本：{text}
涉及的药品：{drugs}

## 要求
1. **提取确切药品对**：从文本和药品列表中，找出一对一或一对多的具体药品组合。例如原文说"warfarin interacts with aspirin, ibuprofen"，输出 ["华法林, 阿司匹林", "华法林, 布洛芬"]
2. **翻译核心内容**：用简短中文描述相互作用机制和处理建议（100 字以内）
3. **判断严重程度**：严重 / 警告 / 轻微

## 输出格式（严格 JSON）
```json
{{
  "pairs": ["药品A, 药品B"],
  "text_cn": "中文描述",
  "severity": "严重|警告|轻微"
}}
```

如果文本中找不到明确的药品对，pairs 返回空数组。
"""


async def translate_one(text: str, drugs: str, delay: float = 0.3) -> dict[str, Any]:
    """翻译单条相互作用"""
    await asyncio.sleep(delay)
    try:
        prompt = TRANSLATE_PROMPT.format(text=text[:800], drugs=drugs[:200])
        resp = await chat_completion(
            messages=[
                {"role": "system", "content": prompt},
                {"role": "user", "content": "请翻译并提取药品对"},
            ],
            temperature=0.1,
            max_tokens=512,
        )
        content = resp["choices"][0]["message"]["content"]
        return parse_llm_json(content)
    except Exception as e:
        return {"pairs": [], "text_cn": f"[翻译失败: {e}]", "severity": "警告"}


async def translate_batch(
    items: list[dict], start: int = 0, end: int | None = None
) -> list[dict]:
    """批量翻译"""
    batch = items[start:end] if end else items[start:]
    results: list[dict] = []

    total = len(batch)
    print(f"翻译 {start} → {start + total} (共 {total} 条)\n")

    for i, item in enumerate(batch):
        pct = (i + 1) / total * 100
        translated = await translate_one(item["text"], item["drugs"])
        results.append(
            {
                **item,
                "pairs": translated.get("pairs", []),
                "text_cn": translated.get("text_cn", item["text"][:200]),
                "severity": translated.get("severity", item.get("severity", "警告")),
            }
        )
        if (i + 1) % 20 == 0:
            print(f"  {i + 1}/{total} ({pct:.0f}%)")
        elif (i + 1) % 5 == 0:
            print(f"  {i + 1}/{total}")

    return results


async def translate_all(
    input_path: str = "data/drug_interactions.json",
    output_path: str = "data/drug_interactions_cn.json",
    limit: int | None = None,
):
    """翻译全部爬虫数据"""
    in_path = Path(input_path)
    if not in_path.exists():
        print(f"文件不存在: {input_path}，请先运行 python -m app.crawler")
        return

    data = json.loads(in_path.read_text(encoding="utf-8"))
    items = data.get("items", data) if isinstance(data, dict) else data

    if limit:
        items = items[:limit]

    print(f"加载 {len(items)} 条英文相互作用")
    print(f"预计耗时: {len(items) * 0.3 / 60:.1f} 分钟\n")

    results = await translate_batch(items)

    out_path = Path(output_path)
    out_path.write_text(
        json.dumps(
            {
                "total": len(results),
                "translated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
                "source": "OpenFDA → DeepSeek 翻译",
                "items": results,
            },
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    # 统计
    sev_count: dict[str, int] = {}
    pair_count = sum(1 for r in results if r.get("pairs"))
    for r in results:
        s = r.get("severity", "警告")
        sev_count[s] = sev_count.get(s, 0) + 1

    print(f"\n翻译完成: {out_path}")
    print(f"  总计: {len(results)} 条")
    print(f"  有明确药品对: {pair_count} 条")
    for s, c in sorted(sev_count.items()):
        print(f"  {s}: {c} 条")

    return results


async def main():
    await translate_all()


if __name__ == "__main__":
    asyncio.run(main())
