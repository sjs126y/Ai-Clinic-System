"""预问诊 Adapter — 装配 Harness + 预问诊工具 + 高强度模式"""

from __future__ import annotations

import json

from app.agents.harness import Harness
from app.agents.memory import MemoryProvider
from app.agents.tool_registry import ToolRegistry
from app.agents.types import AgentResponse, get_mode_preset
from app.agents.triage.prompt import TRIAGE_SYSTEM_PROMPT
from app.agents.triage.tools import (
    TOOL_SCHEMAS,
    ask_patient_question,
    complete_triage,
    create_appointment_tool,
    list_departments_tool,
    list_doctors_tool,
)


class TriageAdapter:
    """预问诊适配器 — 调 harness，转成前端格式"""

    def __init__(self, memory: MemoryProvider, mode: str = "thorough"):
        self.memory = memory
        self.config = get_mode_preset(mode)

        self.tools = ToolRegistry()
        self.tools.register(
            "ask_patient_question",
            TOOL_SCHEMAS["ask_patient_question"],
            ask_patient_question,
            stops_loop=True,
        )
        self.tools.register(
            "list_departments_tool",
            TOOL_SCHEMAS["list_departments_tool"],
            list_departments_tool,
            stops_loop=False,
        )
        self.tools.register(
            "list_doctors_tool",
            TOOL_SCHEMAS["list_doctors_tool"],
            list_doctors_tool,
            stops_loop=False,
        )
        self.tools.register(
            "create_appointment_tool",
            TOOL_SCHEMAS["create_appointment_tool"],
            create_appointment_tool,
            stops_loop=True,
        )
        self.tools.register(
            "complete_triage",
            TOOL_SCHEMAS["complete_triage"],
            complete_triage,
            stops_loop=True,
        )

        self.harness = Harness(
            tools=self.tools,
            system_prompt=TRIAGE_SYSTEM_PROMPT,
            memory=self.memory,
            config=self.config,
        )

    async def run(
        self, user_id: int, message: str, profile_json: dict | None = None
    ) -> dict:
        """执行一轮预问诊，返回前端可用格式"""
        uid = str(user_id)

        # 会话超时：历史超过 15 分钟未活动则自动清除
        ttl = await self.memory.ttl(uid)
        if ttl > 0 and ttl < 15 * 60:
            await self.memory.clear(uid)

        profile_text = None
        if profile_json:
            existing = await self.memory.load(uid)
            if not existing:
                profile_text = (
                    f"患者已有基础信息：{json.dumps(profile_json, ensure_ascii=False)}"
                )

        resp: AgentResponse = await self.harness.run(uid, message, profile_text)

        if resp.type == "tool" and resp.tool_name == "ask_patient_question":
            return {"type": "question", "data": resp.data}
        elif resp.type == "tool" and resp.tool_name == "create_appointment_tool":
            return {"type": "appointment_created", "data": {"appointment": resp.data}}
        elif resp.type == "tool" and resp.tool_name == "complete_triage":
            return {"type": "complete", "data": resp.data}
        elif resp.type == "text":
            return {"type": "question", "data": {"message": resp.content}}
        elif resp.type == "max_steps":
            return {"type": "question", "data": {"message": resp.content}}
        else:
            return {"type": "question", "data": {"message": "预问诊服务暂不可用"}}
