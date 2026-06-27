#!/usr/bin/env python3
"""前端可视化调试 — Playwright 截图 + Mimo vision 模型描述 UI 状态。
用法: uv run python ~/.claude/scripts/eyes.py <url> [--wait 2000]
"""

import base64
import json
import argparse
import sys as _sys
from playwright.sync_api import sync_playwright
import httpx

MIMO_URL = "https://api.xiaomimimo.com/anthropic/v1/messages"
MIMO_KEY = "sk-cygo153l8m8guht3vfjljs8wefcuu37l0vmnu4vd0fm1pl9j"
MIMO_MODEL = "mimo-v2.5"

parser = argparse.ArgumentParser()
parser.add_argument("url")
parser.add_argument("--wait", type=int, default=1500, help="页面加载后等待时间(ms)")
parser.add_argument("--viewport", type=str, default="1440x900")
args = parser.parse_args()

w, h = map(int, args.viewport.split("x"))

print(f"Opening {args.url} ...", flush=True)

with sync_playwright() as p:
    browser = p.chromium.launch()
    context = browser.new_context(viewport={"width": w, "height": h})
    page = context.new_page()

    # 收集 console
    logs: list[str] = []
    page.on("console", lambda m: logs.append(f"[{m.type}] {m.text}"))

    page.goto(args.url, wait_until="networkidle", timeout=15000)
    page.wait_for_timeout(args.wait)

    # 拿页面正文（非图片模式可用）
    body = page.locator("body").inner_text()[:3000]

    screenshot = page.screenshot(full_page=True)
    browser.close()

# 发给 Mimo
img_b64 = base64.b64encode(screenshot).decode()
resp = httpx.post(
    MIMO_URL,
    headers={
        "x-api-key": MIMO_KEY,
        "anthropic-version": "2023-06-01",
        "Content-Type": "application/json",
    },
    json={
        "model": MIMO_MODEL,
        "max_tokens": 1024,
        "messages": [
            {
                "role": "user",
                "content": [
                    {
                        "type": "image",
                        "source": {
                            "type": "base64",
                            "media_type": "image/png",
                            "data": img_b64,
                        },
                    },
                    {
                        "type": "text",
                        "text": (
                            "请用中文简要描述这个页面的 UI 状态、布局问题、可见内容。\n"
                            "重点关注：按钮是否完整、文字是否截断、元素是否对齐、异常空白。\n"
                            "不要评价设计好坏，只描述客观状态。"
                        ),
                    },
                ],
            }
        ],
    },
    timeout=45,
)
resp.raise_for_status()
data = resp.json()

# 兼容多种响应格式
content = data.get("content", [])
if isinstance(content, str):
    text = content
elif isinstance(content, list) and content:
    first = content[0]
    text = first.get("text", first.get("content", str(first)))
elif "choices" in data:
    text = data["choices"][0]["message"]["content"]
else:
    print(
        "Unknown format:", json.dumps(data, ensure_ascii=False)[:1000], file=_sys.stderr
    )
    text = json.dumps(data, ensure_ascii=False)

print("--- 页面描述 ---")
print(text)

if logs:
    print("\n--- Console ---")
    for log in logs[:20]:
        print(log)

# 也打印前 1500 字正文（给非 vision 模型读）
print("\n--- 页面正文(截取) ---")
print(body[:1500])
