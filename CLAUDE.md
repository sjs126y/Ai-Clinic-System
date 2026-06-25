# AI 诊所预约系统

## 项目定位

传统后端 + AI Agent 的简历项目。AI Agent 是系统的一个角色用户，有自己 JWT，调同一套 REST API，在业务流程里做决策。**不做前端，纯后端 + Swagger 文档。**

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
| 异步任务 | Dramatiq + Redis |
| LLM 调用 | httpx 异步（对接 DeepSeek / OpenAI 兼容 API） |
| 包管理 | uv（`uv add` / `uv sync` / `uv run`） |
| 部署 | Docker Compose（PG + Redis + API） |

## 代码要求

- 简洁，别过度设计
- 一个文件尽量不超过 300 行
- 类型标注完整
- 关键逻辑写注释，不写废话注释
- Agent 调用 LLM 时用异步，别阻塞

## Git 规范

- **commit 前必须跑测试**：`pytest` 全绿再提交
- **commit 前格式化**：`ruff format . && ruff check .`
- **先建分支再写代码**：`git checkout -b feat/xxx`
- **commit message 用英文**，格式：`feat: xxx` / `fix: xxx` / `refactor: xxx`
- **不要 commit 到 main**：main 只接受 merge
- **.env 不能提交**，提供 .env.example

## 开发服务管理

启动服务：
```bash
# API (端口 8000)
cd c:\Users\MR\Desktop\ai-clinic && .venv\Scripts\python.exe -m uvicorn app.main:app --host 0.0.0.0 --port 8000

# 前端 (端口 5173)
cd c:\Users\MR\Desktop\ai-clinic\frontend && npx vite --host 0.0.0.0 --port 5173
```

**测试结束后必须杀掉自己开的进程：**
```bash
for /f "tokens=5" %a in ('netstat -ano ^| findstr ":8000 :8001 :8002" ^| findstr LISTENING') do taskkill /F /PID %a
for /f "tokens=5" %a in ('netstat -ano ^| findstr ":5173" ^| findstr LISTENING') do taskkill /F /PID %a
```

如果端口被占用（另一个 CC 的进程），换成 `--port 8001` 或 `--port 8002`。
