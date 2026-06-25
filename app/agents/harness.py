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
from app.agents.types import AgentResponse, HarnessConfig, ToolResult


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

    async def run(
        self, user_id: str, message: str, profile_text: str | None = None
    ) -> AgentResponse:
        """执行一轮对话"""
        messages = await self._build_messages(user_id, message, profile_text)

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
                save_msgs = [m for m in messages if m.get("role") != "system"]
                await self.memory.save(user_id, save_msgs)
                return AgentResponse(
                    type="text",
                    content=msg.get("content", ""),
                )

            # 执行 tool calls — 全部执行完再决定是否停止
            tool_results: list[dict] = []
            stop_result: ToolResult | None = None
            for tc in tool_calls:
                func_name = tc["function"]["name"]
                func_args = json.loads(tc["function"]["arguments"])
                result = await self.tools.dispatch(func_name, func_args)

                tool_msg = {
                    "role": "tool",
                    "tool_call_id": tc["id"],
                    "content": json.dumps(result.data, ensure_ascii=False),
                }
                tool_results.append(tool_msg)

                if result.stops_loop:
                    stop_result = result  # 记下，但不提前退出

            # 所有 tool results 一次性写入 messages
            messages.extend(tool_results)

            # 有停止型工具 → 保存历史，返回
            if stop_result is not None:
                save_msgs = [m for m in messages if m.get("role") != "system"]
                await self.memory.save(user_id, save_msgs)
                return AgentResponse(
                    type="tool",
                    tool_name=tool_calls[-1]["function"]["name"],
                    data=stop_result.data,
                )

            # 全部是非停止工具 → 结果喂回 LLM 继续推理

        # 超出 max_steps
        save_msgs = [m for m in messages if m.get("role") != "system"]
        await self.memory.save(user_id, save_msgs)
        return AgentResponse(
            type="max_steps",
            content="感谢您的描述。我需要更多信息来做出准确的推荐，请再详细说明一下您的主要症状。",
        )

    async def _build_messages(
        self, user_id: str, message: str, profile_text: str | None = None
    ) -> list[dict[str, Any]]:
        """构建消息列表：system_prompt（+ 可选 profile） + 历史（不含 system） + 新消息"""
        messages = [{"role": "system", "content": self.system_prompt}]

        if profile_text:
            messages.append({"role": "system", "content": profile_text})

        history = await self.memory.load(user_id)
        # 不加载历史中的 system 消息（harness 自己提供 system_prompt + profile）
        for entry in history:
            if entry.get("role") != "system":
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
