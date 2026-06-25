"""Harness Agent 引擎 — 自治的对话型 Agent

内部闭环：拉记忆 → 循环(think→act→observe) → 存记忆 → 返回结果。
不关心中间层怎么用结果，只负责执行。
"""

from __future__ import annotations

import json
import sys
from typing import Any

from app.agents.client import chat_completion
from app.agents.memory import MemoryProvider
from app.agents.tool_registry import ToolRegistry
from app.agents.types import AgentResponse, HarnessConfig


class Harness:
    """对话型 Agent — 有工具、有循环、自己管记忆"""

    def __init__(
        self,
        tools: ToolRegistry,
        system_prompt: str,
        memory: MemoryProvider,
        config: HarnessConfig | None = None,
    ):
        self.tools = tools
        self.system_prompt = system_prompt
        self.memory = memory
        self.config = config or HarnessConfig()

    async def run(self, user_id: str, message: str) -> AgentResponse:
        """执行一轮对话"""
        messages = await self._build_messages(user_id, message)

        for step in range(self.config.max_steps):
            # 清理危险的 tool_calls（防御）
            messages = _strip_dangling_tool_calls(messages)

            response = await chat_completion(
                messages=messages,
                tools=self.tools.get_schemas(),
                temperature=self.config.temperature,
                max_tokens=self.config.max_tokens,
                model=self.config.model,
                retry=self.config.retry,
            )

            choice = response["choices"][0]
            msg = choice["message"]
            messages.append(msg)

            tool_calls = msg.get("tool_calls")
            if not tool_calls:
                # 纯文本回复
                await self.memory.save(user_id, messages)
                return AgentResponse(
                    type="text",
                    content=msg.get("content", ""),
                )

            # 执行 tool calls
            tool_results: list[dict] = []
            for tc in tool_calls:
                func_name = tc["function"]["name"]
                func_args = json.loads(tc["function"]["arguments"])
                result = await self.tools.dispatch(func_name, func_args)

                # 合成 tool result message
                messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc["id"],
                        "content": json.dumps(result.data, ensure_ascii=False),
                    }
                )

                if result.stops_loop:
                    # 需要外部干预 → 保存历史，退出
                    await self.memory.save(user_id, messages)
                    return AgentResponse(
                        type="tool",
                        tool_name=func_name,
                        data=result.data,
                    )

                tool_results.append(
                    {"tool_call_id": tc["id"], "role": "tool", "content": json.dumps(result.data, ensure_ascii=False)}
                )

            # 非停止工具的结果喂回 LLM 继续推理
            messages.extend(tool_results)

        # 超出 max_steps
        await self.memory.save(user_id, messages)
        return AgentResponse(
            type="max_steps",
            content="感谢您的描述。我需要更多信息来做出准确的推荐，请再详细说明一下您的主要症状。",
        )

    async def _build_messages(
        self, user_id: str, message: str
    ) -> list[dict[str, Any]]:
        """构建消息列表：system_prompt + 历史 + 新消息"""
        messages = [{"role": "system", "content": self.system_prompt}]

        # 注入患者 profile（如果 Redis 历史第一条是 system 类型则追加）
        history = await self.memory.load(user_id)
        for entry in history:
            messages.append(entry)

        messages.append({"role": "user", "content": message})
        return messages


def _strip_dangling_tool_calls(messages: list[dict]) -> list[dict]:
    """去除末尾没有对应 tool result 的 assistant tool_calls"""
    for j, m in enumerate(messages):
        if m.get("role") == "assistant" and "tool_calls" in m:
            tc_id = m["tool_calls"][0]["id"]
            has_result = any(
                r.get("role") == "tool" and r.get("tool_call_id") == tc_id
                for r in messages[j + 1 :]
                if r.get("role") == "tool"
            )
            if not has_result:
                print(
                    f"WARNING: dangling tool_calls at index {j}, stripping",
                    file=sys.stderr,
                )
                return messages[:j]
    return messages
