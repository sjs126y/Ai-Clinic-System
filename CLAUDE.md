# AI 诊所预约系统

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

```bash
# 后端 (端口 8002)
bash scripts/dev.sh

# 前端 (端口 5173，Vite proxy → 8002)
cd frontend && npm run dev
```

**注意**：
- 不用 `--reload`：Windows 上 WatchFiles 不稳定，file change 检测会杀 worker 导致 in-flight 请求断开（`RemoteProtocolError: Server disconnected`）。改代码后手动重启。
- 如果 8002 被占：`scripts/dev.sh` 会自动 kill 旧进程再启动。
- Vite 端口自适应：5173 被占会自动换 5174。

## 前端调试方法

**核心原则：先确认后端数据正确，再查前端渲染。80% 的"前端 bug"是后端返回的数据不对。**

### 调试流程（从快到慢）

**1. 后端 API 直调（最快，最优先）**

不要打开浏览器，直接用 Python httpx 模拟前端请求，验证数据正确性：

```bash
uv run python << 'EOF'
import httpx, asyncio
async def main():
    async with httpx.AsyncClient() as c:
        # 登录
        r = await c.post("http://localhost:8002/api/auth/login",
            json={"email":"patient@clinic.ai","password":"123456"})
        token = r.json()["access_token"]
        h = {"Authorization": f"Bearer {token}"}
        
        # 模拟前端完整流程：triage → departments → doctors → schedules → book → appointments
        r = await c.post("http://localhost:8002/api/patient/triage/start",
            params={"message": "膝盖疼"}, headers=h)
        print(r.json())  # 检查 type/question/data 字段
        
        r = await c.get("http://localhost:8002/api/patient/appointments", headers=h)
        for a in r.json():
            # 验证关键字段存在
            assert a.get("department"), "department missing!"
            assert a.get("doctor"), "doctor missing!"
            print(f"OK: #{a['id']} {a['department']['name']} {a['doctor']['user']['name']}")
asyncio.run(main())
EOF
```

**用这个方法可以：** 验证预约列表有科室/医生名、排班 days 参数生效、重复预约返回 409、triage card 输出正确字段。

**2. Agent 进程内测试（跳过 HTTP 层）**

Harness agent 的循环/工具/记忆逻辑复杂，HTTP 层会引入 uvicorn 重启、超时等噪音。直接测 adapter：

```bash
uv run python -c "
import asyncio, redis.asyncio as aioredis
from app.config import settings
from app.agents.memory import MemoryProvider
from app.agents.triage.adapter import TriageAdapter

async def main():
    r = aioredis.from_url(settings.redis_url)
    await r.delete('agent:memory:test')
    mem = MemoryProvider(redis=r, ttl=1800)
    adapter = TriageAdapter(memory=mem, mode='thorough')
    
    for msg in ['膝盖疼','运动后','3天','没病史','好的']:
        result = await adapter.run(user_id=999, message=msg)
        print(f'{result[\"type\"]}: {result.get(\"data\",{}).get(\"message\",\"\")[:60]}')
        if result['type'] == 'complete':
            print(f'CARD: {result[\"data\"].get(\"recommended_department\")}')
    
    await r.aclose()
asyncio.run(main())
"
```

**用这个方法可以：** 验证 harness 循环不崩、tool 分发正确、记忆不泄漏、多轮对话后 DeepSeek 不 400。

**3. TypeScript 编译检查（秒级反馈）**

改完前端代码立即验证类型正确：
```bash
cd frontend && npx tsc --noEmit   # 只检查类型，不构建
# 或
cd frontend && npm run build       # 完整构建
```

**4. Playwright E2E（模拟真实浏览器）**

```bash
uv run pytest tests/test_frontend_ux.py -v -s
```

测试场景：患者注册→登录→浏览科室→查看医生排班→预约→管理端面板。
Headless Chromium，每步有 screenshot/assertion。

### 常见前端 bug 速查

| 现象 | 最可能的原因 | 调试方法 |
|------|-------------|---------|
| "预问诊服务暂不可用" | API 500，通常是 DeepSeek 400 | 查 uvicorn 日志的 `httpx.HTTPStatusError` |
| 预约列表只有日期 | `AppointmentOut` 序列化丢字段 | 方法 1：调 API 看 `department`/`doctor` 是否为 null |
| Link 点击后页面无数据 | HashRouter 下 query params 丢失 | 用 `createSearchParams` + object form `to`，不用 string template |
| 刷新页面跳回登录 | AuthContext 鉴权异步，user 初始 null | `useAuth()` 加 `loading`，ProtectedRoute 等 loading 完成 |
| 医生列表全显示"暂不可约" | `days` 参数类型错误 | PostgreSQL `date >= varchar` 报错；传 Python date 对象，不传 isoformat 字符串 |
| 排班按钮不显示 | `useEffect` 依赖数组导致只执行一次 | 确认 `[doctorId]` 依赖包含所有查询参数 |
| uvicorn 突然无响应 | `--reload` 的 WatchFiles 杀了 worker | 不用 `--reload`，手动重启 |
