"""
AI 康复指导 Agent

患者取药后触发，生成个性化康复指导。
"""

from __future__ import annotations

import json
from typing import Any

from app.agents.client import chat_completion, parse_llm_json

RECOVERY_PROMPT = """你是 AI 诊所的康复指导专家。患者刚取完药，请根据处方生成个性化康复指导。

## 患者信息
{patient_info}

## 处方内容
{prescription_text}

## 输出格式
```json
{{
  "medication_reminders": [
    {{
      "drug": "药品名",
      "dosage": "用量",
      "timing": "服用时间（饭前/饭后/睡前等）",
      "note": "注意事项"
    }}
  ],
  "dietary_restrictions": [
    {{
      "restriction": "禁忌内容",
      "reason": "原因"
    }}
  ],
  "follow_up": {{
    "suggested_date": "建议复诊日期（从今天起计算）",
    "reason": "复诊原因",
    "warning_signs": ["需立即就医的警示信号"]
  }}
}}
```
"""


async def generate_recovery_guidance(
    prescription_items: list[dict[str, Any]],
    patient_info: dict,
) -> dict[str, Any]:
    """生成康复指导"""
    drugs_text = "\n".join(
        f"- {i['drug_name']} {i['dosage']} {i['frequency']} {i.get('duration', '')}"
        for i in prescription_items
    )

    prompt = RECOVERY_PROMPT.format(
        patient_info=json.dumps(patient_info, ensure_ascii=False),
        prescription_text=drugs_text or "无",
    )

    messages = [
        {"role": "system", "content": prompt},
        {"role": "user", "content": "请为以上处方生成康复指导"},
    ]

    resp = await chat_completion(messages, temperature=0.3, max_tokens=1024)
    content = resp["choices"][0]["message"]["content"]
    return parse_llm_json(content)
