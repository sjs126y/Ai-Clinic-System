---
name: frontend-eyes
description: 前端可视化调试 — Playwright 截图 + Mimo vision 模型描述 UI 状态, 用于诊断布局、交互和 console 错误
---

# 前端可视化诊断

用 Playwright 打开页面、截图、读 console、调用 Mimo vision 模型描述页面 UI 状态。适用于非 vision 模型（如 DeepSeek v4pro）需要"看"前端时。

## 触发场景

- 用户说"帮我看看前端""打开浏览器""截个图看看"
- 前端报错但不清楚 UI 实际效果
- 改完前端代码想验证渲染结果

## 工具

```bash
uv run python ~/.claude/scripts/eyes.py "<url>" [--wait 2000] [--viewport 1440x900]
```

参数：
- `url`: 完整页面地址（必填），前端默认 `http://127.0.0.1:5174`
- `--wait`: 加载后等待 ms（默认 1500）
- `--viewport`: 视口大小（默认 1440x900）

## 返回内容

1. Mimo vision 模型的中文页面描述（布局、按钮、异常）
2. Console 日志（error/warn/debug）
3. 页面正文文字（前 1500 字）

## 使用流程

1. 确保服务和前端都在运行（curl 验证 health + port）
2. 调 eyes.py → 拿到描述
3. 根据描述判断是否需要修代码
4. 修完后再跑一次验证

## 注意事项

- 页面需要登录时，用 Playwright 先填表单登录
- Mimo API key 和模型在 `~/.claude/scripts/eyes.py` 里
- Playwright Chromium 已预装
- 记得用 `127.0.0.1` 不用 `localhost`（避免 IPv6 解析问题）
