"""工具注册表 — 解耦工具定义和 Agent 循环"""

from __future__ import annotations

from typing import Any, Callable

from app.agents.types import ToolResult


class ToolRegistry:
    """管理工具 schema 和 handler 的注册与分发"""

    def __init__(self):
        self._tools: dict[
            str, dict[str, Any]
        ] = {}  # name → {schema, handler, stops_loop}

    def register(
        self,
        name: str,
        schema: dict[str, Any],
        handler: Callable[..., Any],
        stops_loop: bool = False,
    ):
        """注册一个工具。stops_loop=True 表示执行后退出 Agent 循环。"""
        self._tools[name] = {
            "schema": schema,
            "handler": handler,
            "stops_loop": stops_loop,
        }

    def get_schemas(self) -> list[dict[str, Any]]:
        """返回 OpenAI-compatible function-calling tool schemas"""
        return [t["schema"] for t in self._tools.values()]

    def stops_loop(self, name: str) -> bool:
        """查询工具是否标记为停止循环"""
        t = self._tools.get(name)
        return t["stops_loop"] if t else False

    async def dispatch(self, name: str, args: dict[str, Any]) -> ToolResult:
        """执行工具，返回 ToolResult"""
        t = self._tools.get(name)
        if t is None:
            return ToolResult(
                tool_name=name,
                data={"error": f"Unknown tool: {name}"},
                stops_loop=True,
            )

        try:
            result = await t["handler"](**args)
            raw = result if isinstance(result, dict) else {"value": result}
        except Exception as e:
            raw = {"error": str(e)}

        return ToolResult(
            tool_name=name,
            data=raw,
            stops_loop=t["stops_loop"],
        )
