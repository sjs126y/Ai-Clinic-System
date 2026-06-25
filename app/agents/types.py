"""Agent 共享类型"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class ToolResult:
    """工具执行结果"""

    tool_name: str
    data: dict[str, Any]
    stops_loop: bool = False  # True = 执行后退出循环，控制权交还调用方


@dataclass
class AgentResponse:
    """Harness 的单次执行结果"""

    type: str  # "text" | "tool" | "max_steps" | "error"
    content: str = ""
    tool_name: str | None = None
    data: dict[str, Any] = field(default_factory=dict)


@dataclass
class HarnessConfig:
    """Harness 可配置参数，带默认值"""

    max_steps: int = 5
    temperature: float = 0.3
    max_tokens: int = 1024
    model: str = "deepseek-chat"
    memory_ttl: int = 1800  # Redis 过期秒数
    memory_max_messages: int = 50
    retry: int = 1  # LLM 调用失败重试次数


# ─── 预设模式 ───

MODE_PRESETS: dict[str, HarnessConfig] = {
    "fast": HarnessConfig(
        max_steps=3, temperature=0.6, model="deepseek-flash", max_tokens=512
    ),
    "balanced": HarnessConfig(
        max_steps=5, temperature=0.3, model="deepseek-chat", max_tokens=1024
    ),
    "thorough": HarnessConfig(
        max_steps=8, temperature=0.2, model="deepseek-chat", max_tokens=2048
    ),
    "review": HarnessConfig(
        max_steps=3, temperature=0.2, model="deepseek-chat", max_tokens=2048
    ),
}


def get_mode_preset(mode: str) -> HarnessConfig:
    """获取预设模式配置，未知模式返回 balanced"""
    return MODE_PRESETS.get(mode, MODE_PRESETS["balanced"])
