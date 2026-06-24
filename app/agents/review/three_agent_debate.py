"""
处方审核 — 三 Agent 辩论策略

Agent A（审核官）→ Agent B（反驳官）→ Agent C（裁判官）→ 互评 → 打分
输出：NORMAL / WARNING / BLOCK + 详细评审报告
"""

from __future__ import annotations

import json
from typing import Any

from app.agents.client import chat_completion, parse_llm_json

# ─── Prompts ───

REVIEWER_A_PROMPT = """你是处方审核专家（审核官 Agent A）。你的任务是对处方进行严格审查，找出所有潜在问题。

## 审核维度
1. 药物相互作用：是否存在已知的药物间不良相互作用
2. 剂量适宜性：剂量是否在常规范围内
3. 禁忌症：患者病史/过敏史是否有禁忌
4. 用药时长：疗程是否合理
5. 特殊人群：年龄/性别是否需调整剂量

## 参考知识
检索到的药品相互作用知识：
{rag_context}

## 患者信息
{patient_info}

## 输出格式
请严格按以下 JSON 格式输出（不要输出其他内容）：
```json
{{
  "risk_score": 1-10,
  "issues": [
    {{
      "severity": "严重|警告|轻微",
      "description": "问题描述",
      "related_drugs": ["药品A", "药品B"],
      "evidence": "引用的RAG证据或医学知识"
    }}
  ],
  "overall_assessment": "总体评价"
}}
```
"""

REVIEWER_B_PROMPT = """你是处方审核辩论专家（反驳官 Agent B）。你的任务是挑战 Agent A 的审核结论。

## 你的角色
- 找出 A 可能遗漏的问题（假阴性）
- 挑战 A 中你认为过度保守或不准确的判断（假阳性）
- 补充 A 未考虑的角度

## 参考知识
检索到的药品相互作用知识：
{rag_context}

## 处方信息
{prescription_info}

## Agent A 的审核结论
{a_conclusion}

## 输出格式
```json
{{
  "challenges": [
    {{
      "target": "针对A的哪个判断",
      "challenge_type": "假阳性|假阴性|遗漏",
      "reason": "反驳理由",
      "confidence": 0-1
    }}
  ],
  "additional_issues": [
    {{
      "severity": "严重|警告|轻微",
      "description": "A遗漏的问题",
      "related_drugs": ["药品A"]
    }}
  ],
  "overall_opinion": "对A结论的总体评价"
}}
```
"""

REVIEWER_C_PROMPT = """你是处方审核裁判官（裁判官 Agent C）。你的任务是综合 A 和 B 的意见，做出最终裁决。

## 评分标准
- 安全分 9-10：处方优秀，无重大问题 → NORMAL
- 安全分 6-8：有轻微问题但可接受，建议关注 → WARNING
- 安全分 4-5：存在明确风险，需要修改 → BLOCK
- 安全分 1-3：存在严重风险，禁止通过 → BLOCK

## 处方信息
{prescription_info}

## Agent A（审核官）结论
{a_conclusion}

## Agent B（反驳官）结论
{b_conclusion}

## 输出格式
```json
{{
  "safety_score": 1-10,
  "outcome": "NORMAL|WARNING|BLOCK",
  "confirmed_issues": [
    {{
      "severity": "严重|警告|轻微",
      "description": "确认存在的问题",
      "action_required": "需要的处理"
    }}
  ],
  "dismissed_issues": ["被驳回的A的误判"],
  "final_reasoning": "最终裁决理由"
}}
```
"""

SCORE_A_PROMPT = """评价 Agent {target} 在本次处方审核中的表现。

## 处方与审核
{context}

## {target} 的结论
{target_conclusion}

## 最终裁决
{final_verdict}

## 输出格式
```json
{{
  "hit_rate": 0-1,
  "miss_rate": 0-1,
  "commentary": "简短评价"
}}
```
- hit_rate: {target} 指出的问题中，最终被C确认的比例
- miss_rate: 最终被C确认的问题中，{target} 遗漏的比例
"""


# ─── Review helpers ───


async def _review_agent_a(
    prescription_text: str,
    patient_info: dict,
    rag_context: str,
) -> dict[str, Any]:
    prompt = REVIEWER_A_PROMPT.format(
        rag_context=rag_context or "无相关知识检索结果",
        patient_info=json.dumps(patient_info, ensure_ascii=False),
    )
    messages = [
        {"role": "system", "content": prompt},
        {"role": "user", "content": f"请审核以下处方：\n{prescription_text}"},
    ]
    resp = await chat_completion(messages, temperature=0.2, max_tokens=2048)
    content = resp["choices"][0]["message"]["content"]
    return parse_llm_json(content)


async def _review_agent_b(
    prescription_info: str,
    rag_context: str,
    a_conclusion: dict,
) -> dict[str, Any]:
    prompt = REVIEWER_B_PROMPT.format(
        rag_context=rag_context or "无相关知识检索结果",
        prescription_info=prescription_info,
        a_conclusion=json.dumps(a_conclusion, ensure_ascii=False, indent=2),
    )
    messages = [
        {"role": "system", "content": prompt},
        {"role": "user", "content": "请挑战以上审核结论"},
    ]
    resp = await chat_completion(messages, temperature=0.3, max_tokens=2048)
    content = resp["choices"][0]["message"]["content"]
    return parse_llm_json(content)


async def _review_agent_c(
    prescription_info: str,
    a_conclusion: dict,
    b_conclusion: dict,
) -> dict[str, Any]:
    prompt = REVIEWER_C_PROMPT.format(
        prescription_info=prescription_info,
        a_conclusion=json.dumps(a_conclusion, ensure_ascii=False, indent=2),
        b_conclusion=json.dumps(b_conclusion, ensure_ascii=False, indent=2),
    )
    messages = [
        {"role": "system", "content": prompt},
        {"role": "user", "content": "请做出最终裁决"},
    ]
    resp = await chat_completion(messages, temperature=0.2, max_tokens=2048)
    content = resp["choices"][0]["message"]["content"]
    return parse_llm_json(content)


async def _score_agent(
    target: str,
    target_conclusion: dict,
    final_verdict: dict,
    prescription_info: str,
) -> dict[str, Any]:
    prompt = SCORE_A_PROMPT.format(
        target=target,
        context=f"处方：{prescription_info}\n最终裁决：{json.dumps(final_verdict, ensure_ascii=False)}",
        target_conclusion=json.dumps(target_conclusion, ensure_ascii=False, indent=2),
        final_verdict=json.dumps(final_verdict, ensure_ascii=False, indent=2),
    )
    messages = [
        {"role": "system", "content": prompt},
        {"role": "user", "content": f"请评价 {target} 的表现"},
    ]
    resp = await chat_completion(messages, temperature=0.2, max_tokens=512)
    content = resp["choices"][0]["message"]["content"]
    return parse_llm_json(content)


# ─── Main review function ───


async def run_prescription_review(
    prescription_items: list[dict[str, Any]],
    patient_info: dict,
    rag_context: list[dict[str, str]],
) -> dict[str, Any]:
    """
    执行完整的处方审核辩论。

    Args:
        prescription_items: 处方项目列表 [{"drug_name": "", "dosage": "", "frequency": "", "duration": ""}]
        patient_info: 患者信息 {age, gender, allergies, chronic_conditions, current_meds}
        rag_context: RAG 检索到的相关知识

    Returns:
        {
            "outcome": "NORMAL" | "WARNING" | "BLOCK",
            "safety_score": float,
            "confirmed_issues": [...],
            "a_conclusion": {...},
            "b_conclusion": {...},
            "c_conclusion": {...},
            "agent_scores": [...],
        }
    """
    # 构建处方文本
    drugs_text = "\n".join(
        f"- {i['drug_name']} {i['dosage']} {i['frequency']} {i.get('duration', '')}"
        for i in prescription_items
    )
    prescription_text = f"处方：\n{drugs_text}"

    rag_text = "\n".join(
        f"- [{r['severity']}] {r['drugs']}: {r['rule']}" for r in rag_context
    )

    # 1. Agent A 审核
    a_conclusion = await _review_agent_a(prescription_text, patient_info, rag_text)

    # 2. Agent B 反驳
    b_conclusion = await _review_agent_b(prescription_text, rag_text, a_conclusion)

    # 3. Agent C 裁判
    c_conclusion = await _review_agent_c(prescription_text, a_conclusion, b_conclusion)

    # 4. 互评
    score_a = await _score_agent(
        "Agent A", a_conclusion, c_conclusion, prescription_text
    )
    score_b = await _score_agent(
        "Agent B", b_conclusion, c_conclusion, prescription_text
    )

    outcome = c_conclusion.get("outcome", "WARNING")
    if isinstance(outcome, str):
        outcome = outcome.upper()
        if outcome not in ("NORMAL", "WARNING", "BLOCK"):
            outcome = "WARNING"

    return {
        "outcome": outcome,
        "safety_score": c_conclusion.get("safety_score", 5),
        "confirmed_issues": c_conclusion.get("confirmed_issues", []),
        "a_conclusion": a_conclusion,
        "b_conclusion": b_conclusion,
        "c_conclusion": c_conclusion,
        "agent_scores": [
            {"agent_role": "A", "score": score_a},
            {"agent_role": "B", "score": score_b},
        ],
    }
