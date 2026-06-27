"""处方审核 Adapter — 管道路由 A+B并行→C→互评并行"""

from __future__ import annotations

import asyncio
import json
from typing import Any

from app.agents.client import chat_completion, parse_llm_json
from app.agents.types import get_mode_preset
from app.agents.review.prompts import (
    REVIEWER_A_PROMPT,
    REVIEWER_B_PROMPT,
    REVIEWER_C_PROMPT,
    SCORE_PROMPT,
)


class ReviewAdapter:
    """处方审核适配器 — 3 次串行 LLM 调用（A+B并行→C→互评并行）"""

    def __init__(self, mode: str = "review"):
        self.config = get_mode_preset(mode)

    async def run(
        self,
        prescription_items: list[dict[str, Any]],
        patient_info: dict,
        rag_context: list[dict[str, str]],
    ) -> dict[str, Any]:
        """执行完整审核管道"""

        drugs_text = "\n".join(
            f"- {i['drug_name']} {i['dosage']} {i['frequency']} {i.get('duration', '')}"
            for i in prescription_items
        )
        prescription_text = f"处方：\n{drugs_text}"

        rag_text = "\n".join(
            f"- [{r['severity']}] {r['drugs']}: {r['text']}" for r in rag_context
        )

        # ── Phase 1: Agent A + Agent B 并行 ──
        a_prompt = REVIEWER_A_PROMPT.format(
            rag_context=rag_text or "无相关知识检索结果",
            patient_info=json.dumps(patient_info, ensure_ascii=False),
        )
        b_prompt = REVIEWER_B_PROMPT.format(
            rag_context=rag_text or "无相关知识检索结果",
            prescription_info=prescription_text,
            a_conclusion="Agent A 正在并行审核中，请独立完成你的审核",
        )

        a_result, b_result = await asyncio.gather(
            self._call_reviewer(
                "reviewer_a", a_prompt, f"请审核以下处方：\n{prescription_text}"
            ),
            self._call_reviewer("reviewer_b", b_prompt, "请独立审核以上处方"),
        )

        # ── Phase 2: Agent C 裁判（依赖 A+B）──
        c_result = await self._call_reviewer(
            "reviewer_c",
            REVIEWER_C_PROMPT.format(
                prescription_info=prescription_text,
                a_conclusion=json.dumps(a_result, ensure_ascii=False, indent=2),
                b_conclusion=json.dumps(b_result, ensure_ascii=False, indent=2),
            ),
            "请做出最终裁决",
        )

        # ── Phase 3: 互评并行（依赖 C）──
        score_a, score_b = await asyncio.gather(
            self._score("Agent A", a_result, c_result, prescription_text),
            self._score("Agent B", b_result, c_result, prescription_text),
        )

        outcome = c_result.get("outcome", "WARNING")
        if isinstance(outcome, str):
            outcome = outcome.upper()
            if outcome not in ("NORMAL", "WARNING", "BLOCK"):
                outcome = "WARNING"

        return {
            "outcome": outcome,
            "safety_score": c_result.get("safety_score", 5),
            "confirmed_issues": c_result.get("confirmed_issues", []),
            "a_conclusion": a_result,
            "b_conclusion": b_result,
            "c_conclusion": c_result,
            "agent_scores": [
                {"agent_role": "A", "score": score_a},
                {"agent_role": "B", "score": score_b},
            ],
        }

    async def _call_reviewer(
        self, name: str, system_prompt: str, user_message: str
    ) -> dict[str, Any]:
        """单次审查调用（无工具，无循环，无记忆）"""
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_message},
        ]
        resp = await chat_completion(
            messages=messages,
            temperature=self.config.temperature,
            max_tokens=self.config.max_tokens,
            model=self.config.model,
        )
        content = resp["choices"][0]["message"]["content"]
        return parse_llm_json(content)

    async def _score(
        self,
        target: str,
        target_conclusion: dict,
        final_verdict: dict,
        prescription_info: str,
    ) -> dict[str, Any]:
        prompt = SCORE_PROMPT.format(
            target=target,
            context=f"处方：{prescription_info}\n最终裁决：{json.dumps(final_verdict, ensure_ascii=False)}",
            target_conclusion=json.dumps(
                target_conclusion, ensure_ascii=False, indent=2
            ),
            final_verdict=json.dumps(final_verdict, ensure_ascii=False, indent=2),
        )
        messages = [
            {"role": "system", "content": prompt},
            {"role": "user", "content": f"请评价 {target} 的表现"},
        ]
        resp = await chat_completion(
            messages=messages,
            temperature=self.config.temperature,
            max_tokens=512,
            model=self.config.model,
        )
        content = resp["choices"][0]["message"]["content"]
        return parse_llm_json(content)
