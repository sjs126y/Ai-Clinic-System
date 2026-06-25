"""
AI 预问诊 Agent

多轮对话主循环：患者描述症状 → Agent 追问 → 推荐科室/医生 → 创建预约。
通过 DeepSeek function-calling 决定下一步行动。
"""

from __future__ import annotations

import json
from typing import Any

from app.agents.client import chat_completion
from app.agents.triage_tools import (
    TOOLS,
    list_departments_tool,
    list_doctors_tool,
    create_appointment_tool,
)

SYSTEM_PROMPT = """你是 AI 诊所的预问诊助手。你的任务是通过多轮对话了解患者症状，推荐合适的科室和医生。

## 重要规则
1. **必须覆盖红旗症状**：胸痛、呼吸困难、高热不退（>39°C 持续3天以上）、意识模糊、大出血、剧烈头痛伴呕吐。只要患者提到任何红旗症状，标记 urgency 为 emergency。
2. **追问策略**：先了解主要症状 → 追问部位、持续时间、诱发因素 → 检查红旗症状 → 了解既往病史和用药情况。
3. **推荐时机**：至少覆盖 3 类信息（症状细节、病史、红旗症状）后才能推荐。
4. **不要臆断**：不确定时继续追问，不要编造患者没说过的信息。

## 工具使用
- `ask_patient_question`：向患者提问，用结构化选项方便患者选择
- `list_departments_tool`：查科室列表（推荐前调用）
- `list_doctors_tool`：查医生和排班（确定科室后调用）
- `create_appointment_tool`：创建预约（患者确认推荐后调用）
- `complete_triage`：结束问诊，输出总结和推荐

## 红旗症状清单
- 胸痛 / 胸闷（排除心脏问题）
- 呼吸困难 / 气促
- 高热不退（>39°C 持续 3 天以上）
- 意识模糊 / 昏迷
- 大出血 / 呕血 / 便血
- 剧烈头痛伴呕吐
- 突然视力丧失 / 言语障碍 / 肢体无力
- 严重过敏反应（喉头水肿、全身皮疹）

当患者直接说"我要预约XX科"时，跳过问诊流程，直接帮他查医生并创建预约。"""


async def run_triage(
    patient_id: int,
    patient_message: str,
    conversation_history: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """
    执行一轮预问诊对话。

    Args:
        patient_id: 患者 ID
        patient_message: 患者本轮消息
        conversation_history: 之前的对话历史（从 Redis 读取）

    Returns:
        {
            "type": "question" | "recommendation" | "appointment_created" | "complete",
            "data": {...}  # 根据 type 不同
        }
    """
    if conversation_history is None:
        conversation_history = []

    # 构建消息
    messages = [{"role": "system", "content": SYSTEM_PROMPT}]
    for entry in conversation_history:
        messages.append(entry)
    messages.append({"role": "user", "content": patient_message})

    # 调用 DeepSeek（最多 3 轮 tool calls）
    for _ in range(3):
        import sys
        # Debug: check no dangling tool_calls
        for j, m in enumerate(messages):
            if m.get("role") == "assistant" and "tool_calls" in m:
                has_result = any(
                    r.get("role") == "tool" and r.get("tool_call_id") == m["tool_calls"][0]["id"]
                    for r in messages[j+1:] if r.get("role") == "tool"
                )
                if not has_result:
                    print(f"WARNING: dangling tool_calls at index {j}, stripping", file=sys.stderr)
                    messages = messages[:j]
                    break

        response = await chat_completion(
            messages=messages,
            tools=TOOLS,
            temperature=0.3,
            max_tokens=1024,
        )
        choice = response["choices"][0]
        msg = choice["message"]

        # 添加到消息历史
        messages.append(msg)

        # 检查是否有 tool call
        tool_calls = msg.get("tool_calls")
        if not tool_calls:
            # 纯文本回复：可能是 Agent 在和患者对话
            return {
                "type": "question",
                "data": {
                    "message": msg.get("content", ""),
                    "conversation_history": messages,
                },
            }

        # 执行 tool calls
        tool_results = []
        for tc in tool_calls:
            func_name = tc["function"]["name"]
            func_args = json.loads(tc["function"]["arguments"])

            if func_name == "ask_patient_question":
                # 先加一条 tool result 到历史，否则下一轮 API 400
                messages.append({
                    "role": "tool",
                    "tool_call_id": tc["id"],
                    "content": "patient will answer this question in the next message",
                })
                # 返回结构化的提问给前端展示
                return {
                    "type": "question",
                    "data": {
                        **func_args,
                        "conversation_history": messages,
                    },
                }

            elif func_name == "list_departments_tool":
                departments = await list_departments_tool()
                tool_results.append(
                    {
                        "tool_call_id": tc["id"],
                        "role": "tool",
                        "content": json.dumps(departments, ensure_ascii=False),
                    }
                )

            elif func_name == "list_doctors_tool":
                doctors = await list_doctors_tool(
                    department_id=func_args.get("department_id"),
                    date=func_args.get("date"),
                    gender=func_args.get("gender"),
                    sort_by_score=func_args.get("sort_by_score", False),
                )
                tool_results.append(
                    {
                        "tool_call_id": tc["id"],
                        "role": "tool",
                        "content": json.dumps(doctors, ensure_ascii=False),
                    }
                )

            elif func_name == "create_appointment_tool":
                func_args["patient_id"] = patient_id
                result = await create_appointment_tool(**func_args)
                tool_results.append(
                    {
                        "tool_call_id": tc["id"],
                        "role": "tool",
                        "content": json.dumps(result, ensure_ascii=False),
                    }
                )
                return {
                    "type": "appointment_created",
                    "data": {"appointment": result, "conversation_history": messages},
                }

            elif func_name == "complete_triage":
                messages.append({
                    "role": "tool",
                    "tool_call_id": tc["id"],
                    "content": "triage completed",
                })
                return {
                    "type": "complete",
                    "data": {**func_args, "conversation_history": messages},
                }

        # 将 tool 结果添加回消息并继续
        messages.extend(tool_results)

    # 超过最大轮次
    return {
        "type": "question",
        "data": {
            "message": "感谢您的描述。我需要更多信息来做出准确的推荐，请再详细说明一下您的主要症状。",
            "conversation_history": messages,
        },
    }
