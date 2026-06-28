# WSL 开发环境搭建 & 待办清单

## 环境准备

```bash
# 1. 启动 Docker 容器（PostgreSQL + Redis）
docker compose up -d

# 2. 清理残留 enum 类型（alembic 已降级但类型未清理）
docker compose exec db psql -U clinic -d ai_clinic -c "
DROP TYPE IF EXISTS userrole CASCADE;
DROP TYPE IF EXISTS appointmentstatus CASCADE;
DROP TYPE IF EXISTS reviewoutcome CASCADE;
DROP TYPE IF EXISTS paymenttype CASCADE;
DROP TYPE IF EXISTS paymentstatus CASCADE;
DROP TYPE IF EXISTS period CASCADE;
"

# 3. 迁移 + 种子数据
uv run alembic upgrade head
uv run python -m app.seed

# 4. 启动后端（端口 8002）
bash scripts/dev.sh

# 5. 启动 Celery Worker（处方审核 + 康复指导异步任务）
uv run celery -A app.celery_app worker --concurrency=3 --loglevel=info

# 6. 启动前端（端口 5173，Vite proxy → 8002）
cd frontend && npm run dev
```

## 测试账号

| 角色 | 邮箱 | 密码 |
|------|------|------|
| 管理员 | admin@clinic.ai | admin123 |
| AI Agent | agent@clinic.ai | agent123 |
| 医生 | d_张心远@clinic.ai | 123456 |
| 患者 | patient@clinic.ai | 123456 |

## 待修复项

### 1. 数据库迁移

- **CANCELLED 状态**：已在 Python 模型 `AppointmentStatus` 中定义，但 init migration 不包含。迁移后需手动执行：
  ```sql
  ALTER TYPE appointmentstatus ADD VALUE IF NOT EXISTS 'CANCELLED';
  ```

### 2. 前端

- **预约详情页 `AppointmentDetail.tsx`**：PENDING 状态下取消按钮旁有支付按钮，确认逻辑正确
- **错误提示**：管理页面（Departments、OrderItems）的 `catch` 块参考 `Doctors.tsx` 的写法，显示 `e?.response?.data?.detail` + status code 回退

### 3. Celery 处方审核

- Windows 下需 `--pool=solo`，WSL 下 prefork 应正常工作
- 启动 worker 后测试：医生端开处方 → 确认 AI 审核出结果（NORMAL / WARNING / BLOCK）
- BGE-M3 嵌入模型在 WSL 下应能正常加载，RAG 检索可用

### 4. Harness Agent 重构（代码已写，待验证）

计划文件：`.claude/plans/distributed-dancing-lake.md`

新增文件：
- `app/agents/harness.py` — Harness 引擎（循环 + 工具分发 + 记忆管理）
- `app/agents/memory.py` — MemoryProvider（Redis 封装）
- `app/agents/tool_registry.py` — ToolRegistry
- `app/agents/types.py` — AgentResponse / ToolResult / HarnessConfig
- `app/agents/triage/prompt.py` — 预问诊 system prompt
- `app/agents/triage/tools.py` — 5 个预问诊工具
- `app/agents/triage/adapter.py` — TriageAdapter
- `app/agents/review/prompts.py` — A/B/C/Score prompt
- `app/agents/review/adapter.py` — ReviewAdapter

待验证：
- [ ] 预问诊多轮对话正常
- [ ] 对话历史持久化到 Redis（刷新页面能恢复）
- [ ] 清除对话功能（DELETE /patient/triage/history）
- [ ] 处方审核三 Agent 辩论正常出结果 + 评分
- [ ] `pytest` 全绿

### 5. 可配置 Agent 强度模式

```python
HARNESS_CONFIG = {
    "max_steps": 5,
    "temperature": 0.3,
    "max_tokens": 1024,
    "model": "deepseek-chat",
    "memory_ttl": 1800,   # Redis 过期 30min
    "retry": 1,
}

# 预设模式
# fast:      max_steps=3, temperature=0.6, model=deepseek-flash
# balanced:  max_steps=5, temperature=0.3, model=deepseek-chat  (默认)
# thorough:  max_steps=8, temperature=0.2, model=deepseek-chat
# review:    max_steps=3, temperature=0.2, model=deepseek-chat
```

## Windows → WSL 差异

| 项 | Windows | WSL |
|----|---------|-----|
| Celery pool | `--pool=solo` | prefork（默认） |
| BGE-M3 RAG | segfault，跳过 | 正常加载 |
| `--reload` | 不稳定杀 worker | 正常 |
| dev.sh | netstat PID 列用 `$NF` | 用 `$5` 或 `$NF` 都行 |
| 文件换行 | CRLF 问题 | LF 正常 |
