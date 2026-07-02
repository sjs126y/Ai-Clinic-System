"""DeepSeek API 客户端（httpx 异步）"""

from __future__ import annotations

import asyncio
import json
from typing import Any

import httpx

from app.config import settings

TIMEOUT = httpx.Timeout(120.0, connect=10.0)
_client: httpx.AsyncClient | None = None


def _get_client() -> httpx.AsyncClient:
    global _client
    if _client is None or _client.is_closed:
        _client = httpx.AsyncClient(timeout=TIMEOUT)
    return _client


async def chat_completion(
    messages: list[dict[str, Any]],
    tools: list[dict[str, Any]] | None = None,
    temperature: float = 0.3,
    max_tokens: int = 2048,
    model: str | None = None,
    retry: int = 1,
) -> dict[str, Any]:
    """
    调用 DeepSeek Chat Completion API。

    Args:
        model: 模型名，默认用 settings.deepseek_model
        retry: 失败重试次数（0 = 不重试）
    """
    url = f"{settings.deepseek_base_url}/chat/completions"
    headers = {
        "Authorization": f"Bearer {settings.deepseek_api_key}",
        "Content-Type": "application/json",
    }
    payload: dict[str, Any] = {
        "model": model or settings.deepseek_model,
        "messages": messages,
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    if tools:
        payload["tools"] = tools
        payload["tool_choice"] = "auto"

    last_err = None
    for attempt in range(retry + 1):
        try:
            client = _get_client()
            resp = await client.post(url, json=payload, headers=headers)
            resp.raise_for_status()
            return resp.json()
        except Exception as e:
            last_err = e
            if attempt < retry:
                await asyncio.sleep(1 * (attempt + 1))  # 递增等待

    raise last_err  # type: ignore[misc]


def parse_llm_json(text: str) -> dict[str, Any]:
    """从 LLM 输出中提取 JSON（处理 markdown code block 包裹）"""
    text = text.strip()
    if not text:
        raise ValueError("LLM returned empty response")
    if text.startswith("```"):
        # 去掉 ```json ... ``` 包裹
        lines = text.split("\n")
        lines = [line for line in lines if not line.startswith("```")]
        text = "\n".join(lines).strip()
    return json.loads(text)
