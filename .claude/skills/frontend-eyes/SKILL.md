---
name: vision
description: 前端可视化 + 通用识图 — 截图/本地图片 → Mimo vision 模型描述，支持元素审查、移动端、前后对比、前端审计
---

# 视觉识别

调用 Mimo vision 模型（mimo-v2.5），看截图或图片并返回中文描述。补 non-vision 模型（DeepSeek）的短板。

## 模式速查

```bash
# 通用识图
eyes.py --image ~/screenshot.png
eyes.py --image ~/photo.png --prompt "图中有什么文字？翻译出来"

# 前端 — 快速看页面
eyes.py http://127.0.0.1:5173/#/login

# 前端 — 审查模式（布局/可读性/对比度/溢出）
eyes.py http://127.0.0.1:5173/#/admin/dashboard --audit

# 前端 — 截取单个组件
eyes.py http://127.0.0.1:5173/#/patient/appointments --selector ".appointment-card"

# 前端 — 移动端视口
eyes.py http://127.0.0.1:5173/#/patient/departments --mobile

# 前端 — 修复前后对比
eyes.py http://127.0.0.1:5173/#/admin/departments --compare http://127.0.0.1:5173/#/admin/departments-old

# 自定义提示词
eyes.py http://127.0.0.1:5173/ --prompt "这个弹窗的关闭按钮在什么位置？是否可见？"
```

## 参数

| 参数 | 说明 | 示例 |
|------|------|------|
| `url` | 页面地址（URL 模式） | `http://127.0.0.1:5173` |
| `--image` / `-i` | 本地图片路径 | `~/Desktop/shot.png` |
| `--audit` / `-a` | 前端全面审查（布局/文字/按钮/对比度） | — |
| `--selector` / `-s` | CSS 选择器，只截匹配元素 | `.card`, `#modal` |
| `--compare` / `-c` | 对比 URL（修复前后） | 另一个页面地址 |
| `--mobile` / `-m` | iPhone 14 视口 390×844 | — |
| `--prompt` / `-p` | 自定义提示词 | `"这个按钮有文字吗？"` |
| `--wait` | 加载后等待 ms | `3000` |
| `--viewport` | 视口 WxH | `1920x1080` |

## 返回内容

**URL 模式:**
1. Mimo 中文页面描述（根据模式切换 prompt）
2. Console 错误/警告（只显示 error/warn）
3. Network HTTP 4xx/5xx 错误统计
4. 页面文本（前 25 行）

**本地图片模式:**
1. Mimo 中文图片描述

## 典型工作流

### 改完代码验证效果
```bash
# 1. 开页面看看
eyes.py http://127.0.0.1:5173/#/patient/appointments
# 2. 如果描述发现布局问题 → 修代码
# 3. 重跑验证
eyes.py http://127.0.0.1:5173/#/patient/appointments
```

### 修复前后对比
```bash
eyes.py http://127.0.0.1:5173/#/admin/departments --compare http://staging:5173/#/admin/departments
```

### PR 审查 — 前端审计
```bash
eyes.py http://127.0.0.1:5173/#/doctor/dashboard --audit
```

## 脚本路径

`~/.claude/scripts/eyes.py` — 调用 Mimo API（api.xiaomimimo.com），需要网络。

## 要求

- Playwright Chromium（URL 模式需要，已预装）
- 运行命令用的 Python 环境需要 `httpx` 和 `playwright`
- Mimo API key 已内置在脚本中
- 用 `127.0.0.1` 不用 `localhost`（避免 IPv6）
