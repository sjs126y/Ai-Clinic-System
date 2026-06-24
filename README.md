# AI 诊所预约系统

传统后端 + AI Agent 的医疗预约系统。AI Agent 作为系统角色用户，持 JWT 调用 REST API，在业务流程中做决策。

## 快速启动

```bash
# 1. 启动基础设施
docker compose up -d

# 2. 安装依赖
uv sync

# 3. 初始化数据库
uv run alembic upgrade head

# 4. 写入种子数据（科室/医生/排班）
uv run python -m app.seed

# 5. 启动服务
uv run uvicorn app.main:app --reload

# 6. 打开 Swagger 文档
# http://localhost:8000/docs
```

## 测试账号

| 角色 | 邮箱 | 密码 |
|------|------|------|
| 管理员 | admin@clinic.ai | admin123 |
| AI Agent | agent@clinic.ai | agent123 |
| 医生 | d_张心远@clinic.ai | 123456 |
| 医生 | d_王神经@clinic.ai | 123456 |

## 核心功能

### AI 预问诊（可选）
患者描述症状 → AI 多轮追问 → 推荐科室/医生/紧急程度 → 创建预约

### AI 处方审核（三 Agent 辩论）
医生开处方 → RAG 检索药品知识 → 审核官 → 反驳官 → 裁判官 → 打分裁决

### 医生评分
患者评价 → 隐藏分仅 AI 可见

## 技术栈

FastAPI + PostgreSQL 16 + PGVector + Redis + DeepSeek + uv
