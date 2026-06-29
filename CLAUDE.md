# AI 诊所预约系统

## 并行优先

每次发消息时，独立的 Bash/Read/Edit/Write 调用必须一次消息内并行发出。判断标准：第二个操作的结果不依赖第一个操作的输出 → 并行。示例：清 Redis + 改文件 + 查 health + git status 全发一次消息。

## 项目定位

全栈项目：FastAPI 后端 + React/Vite/TypeScript/Tailwind 前端。AI Agent 是系统的一个角色用户，持 JWT 调同一套 REST API，在业务流程里做决策。

## 核心需求

### 三端角色
- 患者端：AI 预问诊 → 预约挂号 → 取药 → AI 康复指导
- 医生端：看诊 → 开处方 → 看 AI 审核结果
- 管理端：科室/医生/药品管理（后期）

### 状态机（6 个状态）
待预约 → AI预问诊 → 已预约 → 就诊中 → AI处方审核 → 开药中 → 已取药 → AI康复指导

### AI 介入点

**1. AI 预问诊（患者端）**
患者描述症状 → Agent 多轮追问（部位、时长、病史、红旗症状）→ 推荐科室+医生+紧急程度 → 创建预约。必须问到红旗症状才能放行。

**2. AI 处方审核（医生端，核心功能）**
医生提交处方 → RAG 检索相关知识 → 三 Agent 辩论：
- Agent A（审核官）：初审处方，列出问题
- Agent B（反驳官）：挑战 A 的结论，补充遗漏
- Agent C（裁判官）：综合裁决，输出 normal / warning / block

每次辩论结束自动互评各 Agent 表现（命中率、遗漏率），存入 agent_scores 表。

**3. AI 康复指导（患者取药后触发）**
生成用药提醒 + 饮食禁忌 + 复诊建议，推送给患者。

### RAG 系统
- 知识库：预设 20-30 条药品相互作用规则（非真实医疗数据，demo 用）
- 嵌入模型存入 PGVector
- Agent 辩论时检索相关知识作为证据

## 技术栈

| 层 | 选型 |
|----|------|
| Web 框架 | FastAPI（Pydantic v2，异步） |
| 数据库 | PostgreSQL 16 + PGVector |
| ORM | SQLAlchemy 2.0 + asyncpg |
| 迁移 | Alembic |
| 嵌入模型 | BGE-M3（1024 维） |
| 异步任务 | Celery + Redis（处方审核、康复指导） |
| LLM 调用 | httpx 异步（对接 DeepSeek / OpenAI 兼容 API） |
| 包管理 | uv（`uv add` / `uv sync` / `uv run`） |
| 部署 | Docker Compose（PG + Redis + API） |

## 工作习惯

- **并行优先**：独立的 Bash/Read/Write/Edit 调用一次消息多发，不等结果就发下一个。只有后面的依赖前面的输出时才顺序等。几个独立的检查（health/git/config）一起发，一次往返搞定。
- **后台任务不阻塞等**：耗时命令用 `run_in_background: true`，隔一阵用 `TaskOutput(block=false)` 看一眼就行，不要 `TaskOutput(block=true)` 死等。
- 简洁，别过度设计
- 一个文件尽量不超过 300 行
- 类型标注完整
- 关键逻辑写注释，不写废话注释
- Agent 调用 LLM 时用异步，别阻塞
- **别自作主张**：用户问什么答什么，不要用户问问题你跑去装软件。被拒了就停，别换方法强推。

## Git 规范

- **commit message 必须详细**：写清楚改了哪个文件、为什么改、怎么修的。格式：`type: what changed — why`。示例：
  ```
  fix: remove hardcoded admin credentials from Login.tsx
  
  Login page footer displayed "测试: admin@clinic.ai / admin123" visible
  to any visitor. Deleted the line. Added client-side validation
  (email format, password min length, name required on register).
  ```
  不要写 `fix: some bugs` 这种废话。
- **commit 前必须跑测试**：`pytest` 全绿再提交。测试默认只验证不改代码——发现问题先报告，确认后再修。
- **commit 前格式化**：`ruff format . && ruff check .`
- **先建分支再写代码**：`git checkout -b feat/xxx`
- **commit message 用英文**
- **不要 commit 到 main**：main 只接受 merge
- **.env 不能提交**，提供 .env.example
- **修完代码默认重启服务**：改完 backend 后自动跑 `bash scripts/dev.sh` 重启，不要问用户要不要重启。

## 开发服务管理

**启动前必须先启动 Docker**（PostgreSQL + Redis 依赖）：

```bash
# 启动容器（项目根目录下）
docker compose up -d
```

```bash
# 后端 (端口 8002)
bash scripts/dev.sh

# Celery Worker（审核 + 康复指导异步任务）
# 必须用 --pool=solo，prefork 跟 asyncpg 连接池冲突
uv run celery -A app.celery_app worker --pool=solo --loglevel=info

# Flower 监控面板（端口 5555，查看任务状态）
uv run celery -A app.celery_app flower --port=5555

# 前端 (端口 5174，Vite proxy → 8002)
cd frontend && npm run dev
```

**注意**：改代码后手动重启。Vite 端口自适应（5173 被占自动换 5174）。
**WSL**：5173 被 Windows 宿主持有（ss/lsof 看不到），Vite 必然跳到 5174。所有测试已统一用 5174。

## 前端调试

项目配置了 MCP 浏览器工具（`.mcp.json`）：`claude-eyes`（截图/console/交互）+ `playwright-react-debug-mcp`（React 组件树/props/state/性能）+ `playwright`（`@playwright/mcp`，必须 `--browser chromium`，不能用默认 chrome channel，因为 WSL 没装系统 Chrome）。**修改 `.mcp.json` 后需重启 session 生效。**

### 调试原则

三层递进，AI 自行判断用哪层：

1. **API 直调** — httpx 模拟前端请求，验证数据正确性（最快，适用于数据问题）
2. **MCP 浏览器** — Claude 直接开浏览器截图、读 console、点按钮、查 React 状态（适用于 UI/交互/布局问题）
3. **Agent 进程内** — 跳过 HTTP 层直测 harness 循环（适用于 Agent 逻辑/tool 分发/记忆 bug）

### 关键提醒

- 先确认后端返回什么再查前端渲染
- PostgreSQL `date` 列比较必须传 Python `date` 对象，不能传 `.isoformat()` 字符串
- HashRouter 下 query params 用 `createSearchParams` + object form `to`
- AuthContext 鉴权是异步的，刷新时 user 初始为 null，需要 `loading` 状态

## 环境变量注意事项

- **VIRTUAL_ENV 冲突**：如果终端有残留的 `VIRTUAL_ENV` 环境变量指向其他项目，会覆盖本项目 venv。跑 Python 命令前先 `unset VIRTUAL_ENV` 或 `export VIRTUAL_ENV=`。
- **Python 路径**：优先使用项目 venv：`.venv/bin/python`。`uv run` 在 WSL 下可能走错 venv，显式路径更可靠。
