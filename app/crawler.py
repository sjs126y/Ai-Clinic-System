"""
OpenFDA + DailyMed 药品相互作用爬虫

数据源: https://api.fda.gov/drug/label.json
"""

from __future__ import annotations

import asyncio
import json
import re
import time
from pathlib import Path

import httpx

FDA_BASE = "https://api.fda.gov/drug/label.json"
DATA_DIR = Path(__file__).parent.parent / "data"

# 重点关注的药品（常用药，容易有相互作用的）
TARGET_DRUGS = [
    "warfarin",
    "aspirin",
    "clopidogrel",
    "apixaban",
    "rivaroxaban",
    "metformin",
    "insulin",
    "glipizide",
    "glyburide",
    "lisinopril",
    "enalapril",
    "losartan",
    "amlodipine",
    "atorvastatin",
    "simvastatin",
    "rosuvastatin",
    "omeprazole",
    "pantoprazole",
    "ranitidine",
    "ibuprofen",
    "naproxen",
    "celecoxib",
    "amoxicillin",
    "ciprofloxacin",
    "azithromycin",
    "doxycycline",
    "fluoxetine",
    "sertraline",
    "paroxetine",
    "methotrexate",
    "prednisone",
    "levothyroxine",
    "digoxin",
    "furosemide",
    "spironolactone",
    "phenytoin",
    "carbamazepine",
    "valproic",
    "cyclosporine",
    "tacrolimus",
    "theophylline",
    "allopurinol",
    "colchicine",
    "lithium",
]

SEVERITY_PATTERNS = {
    "严重": [
        r"contraindicated",
        r"do not (co-)?administer",
        r"serious (adverse|bleeding|toxicity|arrhythmia)",
        r"life.?threatening",
        r"fatal",
        r"increase.*bleeding risk",
        r"increase.*QT.*interval",
    ],
    "警告": [
        r"caution",
        r"monitor (closely|carefully)",
        r"may (increase|decrease|reduce|enhance|prolong)",
        r"should be (monitored|avoided|reduced)",
        r"reduce.*dose",
        r"adjust.*dose",
        r"potential.*interaction",
        r"drug.?drug.*interaction",
    ],
    "轻微": [
        r"minor",
        r"mild",
        r"no significant",
        r"not (expected|anticipated|likely)",
        r"limited.*evidence",
        r"case.*report",
    ],
}


def classify_severity(text: str) -> str:
    """根据文本中的关键词判断严重程度"""
    text_lower = text.lower()
    for severity, patterns in SEVERITY_PATTERNS.items():
        for pat in patterns:
            if re.search(pat, text_lower):
                return severity
    return "警告"  # 默认


async def fetch_drug_labels(
    drug_name: str, limit: int = 5, delay: float = 1.0
) -> list[dict]:
    """查询 OpenFDA，获取指定药品的标签列表"""
    await asyncio.sleep(delay)  # FDA API 限频
    url = f"{FDA_BASE}?search=openfda.generic_name:{drug_name}+OR+openfda.brand_name:{drug_name}&limit={limit}"
    try:
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.get(url)
            if resp.status_code != 200:
                print(f"  [{drug_name}] HTTP {resp.status_code}")
                return []
            data = resp.json()
            return data.get("results", [])
    except Exception as e:
        print(f"  [{drug_name}] Error: {e}")
        return []


def extract_interactions(label: dict, source_drug: str) -> list[dict]:
    """从标签中提取涉及其他药品的相互作用段落"""
    interactions_text = label.get("drug_interactions", [""])[0]
    if not interactions_text or len(interactions_text) < 50:
        return []

    brand = (
        label.get("openfda", {}).get("brand_name", [source_drug]) or [source_drug]
    )[0]
    generic = (
        label.get("openfda", {}).get("generic_name", [source_drug]) or [source_drug]
    )[0]

    results: list[dict] = []

    # 尝试按段落/句子拆分
    sentences = re.split(r"(?<=[.;])\s+", interactions_text)

    for sent in sentences:
        sent = sent.strip()
        if len(sent) < 30:
            continue

        # 检查是否提到了其他目标药品
        mentioned: list[str] = []
        for drug in TARGET_DRUGS:
            if drug.lower() != source_drug.lower() and re.search(
                rf"\b{re.escape(drug)}\b", sent, re.IGNORECASE
            ):
                mentioned.append(drug)

        if not mentioned:
            continue

        severity = classify_severity(sent)
        results.append(
            {
                "drugs": f"{brand} ({generic}), {', '.join(mentioned)}",
                "severity": severity,
                "text": sent.strip()[:500],
                "source": f"OpenFDA: {brand}",
                "source_drug": source_drug,
            }
        )

    return results


async def crawl_all(limit_per_drug: int = 5) -> list[dict]:
    """爬取所有目标药品的相互作用数据"""
    all_interactions: list[dict] = []
    seen: set[str] = set()

    print(f"开始爬取 {len(TARGET_DRUGS)} 种药品的相互作用数据...")
    print(f"每个药品最多 {limit_per_drug} 个标签\n")

    for i, drug in enumerate(TARGET_DRUGS):
        pct = (i + 1) / len(TARGET_DRUGS) * 100
        print(f"[{i + 1}/{len(TARGET_DRUGS)}] {drug} ({pct:.0f}%)")

        labels = await fetch_drug_labels(drug, limit=limit_per_drug, delay=0.5)

        for label in labels:
            interactions = extract_interactions(label, drug)
            for item in interactions:
                # 去重
                key = f"{item['drugs']}|{item['text'][:100]}"
                if key not in seen:
                    seen.add(key)
                    all_interactions.append(item)

        if labels:
            print(
                f"  -> {len(labels)} labels, {len(all_interactions)} total interactions so far"
            )

    return all_interactions


async def save_results(interactions: list[dict]) -> Path:
    """保存爬取结果到 JSON 文件"""
    DATA_DIR.mkdir(exist_ok=True)
    out_path = DATA_DIR / "drug_interactions.json"

    output = {
        "total": len(interactions),
        "crawled_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "source": "OpenFDA Drug Labeling API",
        "items": interactions,
    }

    out_path.write_text(
        json.dumps(output, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return out_path


def print_stats(interactions: list[dict]):
    """打印统计信息"""
    severities: dict[str, int] = {}
    for item in interactions:
        sev = item["severity"]
        severities[sev] = severities.get(sev, 0) + 1

    print(f"\n{'=' * 50}")
    print("爬取完成!")
    print(f"总条数: {len(interactions)}")
    print("严重程度分布:")
    for sev, count in sorted(severities.items()):
        print(f"  {sev}: {count}")
    print(f"{'=' * 50}")


async def main():
    interactions = await crawl_all(limit_per_drug=5)
    if interactions:
        path = await save_results(interactions)
        print(f"数据已保存: {path}")
        print_stats(interactions)
    else:
        print("未获取到数据")


if __name__ == "__main__":
    asyncio.run(main())
