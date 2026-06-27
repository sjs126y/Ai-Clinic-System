# AI 诊所预约系统

传统后端 + AI Agent 的医疗预约系统。AI Agent 作为系统角色用户，持 JWT 调用 REST API，在业务流程中做决策。

## 快速启动

```bash
# 1. 启动基础设施
docker compose up -d          # PostgreSQL 16 + Redis

# 2. 安装依赖
uv sync

# 3. 初始化数据库
uv run alembic upgrade head

# 4. 写入种子数据（8科室/28医生/14天排班/361药品/知识库）
uv run python -m app.seed

# 5. 启动后端 (端口 8002)
uv run uvicorn app.main:app --host 0.0.0.0 --port 8002

# 6. 启动 Celery Worker（处方审核+康复指导异步任务）
uv run celery -A app.celery_app worker --concurrency=3 --loglevel=info

# 7. 启动 Flower 监控（端口 5555，可选）
uv run celery -A app.celery_app flower --port=5555

# 8. 启动前端 (端口 5173)
cd frontend && npm install && npm run dev

# 9. 打开前端
# http://localhost:5173
```

## 测试账号

### 管理员
- `admin@clinic.ai` / `admin123` — 系统管理

### AI Agent
- `agent@clinic.ai` / `agent123` — 系统角色，持 JWT 调 API

### 医生（密码均为 `123456`）
| 邮箱 | 姓名 | 科室 | 职称 |
|------|------|------|------|
| d_张心远@clinic.ai | 张心远 | 心内科 | 主任医师 |
| d_李心洁@clinic.ai | 李心洁 | 心内科 | 副主任医师 |
| d_王志明@clinic.ai | 王志明 | 心内科 | 主治医师 |
| d_陈神经@clinic.ai | 陈神经 | 神经内科 | 主任医师 |
| d_赵敏慧@clinic.ai | 赵敏慧 | 神经内科 | 副主任医师 |
| d_刘消化@clinic.ai | 刘消化 | 消化内科 | 主任医师 |
| d_孙晓芳@clinic.ai | 孙晓芳 | 消化内科 | 副主任医师 |
| d_周呼吸@clinic.ai | 周呼吸 | 呼吸内科 | 主任医师 |
| d_吴晓明@clinic.ai | 吴晓明 | 呼吸内科 | 副主任医师 |
| d_郑骨科@clinic.ai | 郑骨科 | 骨科 | 主任医师 |
| d_冯建华@clinic.ai | 冯建华 | 骨科 | 副主任医师 |
| d_黄儿科@clinic.ai | 黄儿科 | 儿科 | 主任医师 |
| d_杨丽华@clinic.ai | 杨丽华 | 儿科 | 副主任医师 |
| d_沈皮肤@clinic.ai | 沈皮肤 | 皮肤科 | 主任医师 |
| d_吕方@clinic.ai | 吕方 | 皮肤科 | 主治医师 |
| d_许眼科@clinic.ai | 许眼科 | 眼科 | 主任医师 |
| d_何明@clinic.ai | 何明 | 眼科 | 副主任医师 |

### 患者
- `patient@clinic.ai` / `123456`

## 状态机（8 状态）

```
PENDING → TRIAGE → CONFIRMED → IN_CONSULTATION → PRESCRIPTION_REVIEW → DISPENSING → DISPENSED → RECOVERY
 待预约    AI预问诊    已预约        就诊中           AI处方审核         开药中       已取药      康复指导
```

## 核心功能

### 三端角色
- **患者端**：浏览科室/医生 → AI 预问诊（多轮追问 → 推荐科室+医生+紧急度）→ 支付挂号费 → 预约挂号 → 查看就诊记录/处方 → 支付药费 → 确认取药 → AI 康复指导 → 评价 → 一键复诊
- **医生端**：今日患者列表（搜索+状态筛选+30s自动刷新）→ 开始看诊 → 填写就诊记录（诊断/主诉/查体）→ 开医嘱（药品/检查/输液/治疗/转诊）→ 查看 AI 审核结果 → 查看排班
- **管理端**：统计面板（状态分布+审核通过率）→ 科室/医生 CRUD → 医嘱项目管理（5 种类型）→ 处方升级处理（红点通知）→ RAG 知识库管理

### 支付系统
挂号费 ¥10 + 药费按处方计算（药品 ¥10/项、检查 ¥20、输液/治疗 ¥15、转诊 ¥5）。

```
患者点"支付" → POST /api/payment/create → 跳转收银台 → 模拟支付成功
  → POST /api/payment/callback → 幂等校验 → status=PAID
  → PENDING→CONFIRMED（挂号）/ DISPENSING→DISPENSED→康复指导（药费）
```

Gateway 接口与支付宝 SDK 一致，换真支付只改 `app/payment_gateway.py`。

### AI 预问诊（Harness Agent）
患者描述症状 → Agent 多轮追问（部位、时长、病史、红旗症状）→ 推荐科室+医生+紧急程度 → 创建预约。对话历史 Redis 持久化，30min TTL。支持 fast/balanced/thorough 三种强度模式。

### 就诊记录 + 医嘱系统
医生填写诊断、主诉、查体、备注 → 创建就诊记录（VisitRecord），支持 5 种医嘱类型：

| 类型 | 说明 | 数据 |
|------|------|------|
| 💊 药品 | 药品搜索自动补全（267 条） | 剂量/频次/天数 |
| 🔬 检查 | 检查项目搜索（20 条） | 部位/备注 |
| 💧 输液 | 输液药品搜索 | 剂量/频次/滴速 |
| 🟡 治疗 | 治疗项目搜索（15 条） | 方式/频次 |
| 🔴 转诊 | 转诊科室搜索（8 条） | 科室/原因 |

### AI 处方审核（三 Agent 辩论 + Celery）
医生提交处方 → Celery 异步任务 → RAG 检索药品知识 → 三 Agent 辩论：
1. **Agent A（审核官）**：初审处方，列出问题
2. **Agent B（反驳官）**：挑战 A 的结论，补充遗漏
3. **Agent C（裁判官）**：综合裁决，输出 NORMAL / WARNING / BLOCK

A+B 并行调用，C 依赖 A+B，评分并行计算。辩论结束自动互评（命中率/遗漏率），存入 agent_scores 表。非药品类型（检查/治疗/转诊）跳过药物相互作用检索。BLOCK 时 Redis 计数，管理端导航实时红点通知。

### AI 康复指导 + 一键复诊
取药确认后 Celery 异步生成用药提醒 + 饮食禁忌 + 复诊建议。患者端展示完整的 AI 康复指导卡片，提供「一键复诊」按钮跳转预问诊。

### Redis 缓存体系

| Key | 用途 | 策略 |
|-----|------|------|
| `cache:medicines` | 361 条药品/检查/治疗搜索 | 启动加载 + 增删改刷新 |
| `cache:depts:all` | 9 条科室 | 读穿透 + 写穿透 |
| `cache:docs:patient:all` | 医生患者端视图 | 读穿透 + 写穿透 |
| `agent:memory:{uid}` | 预问诊对话历史 | 30min TTL |
| `rate:login:{ip}` | 登录限流 20次/分 | 60s 滑动窗口 |
| `rate:triage:{ip}` | 预问诊限流 10次/分 | 60s 滑动窗口 |
| `sched:available:{doc}:{date}:{period}` | 排班余量 | 实时 DECR/INCR，凌晨过期 |
| `admin:blocked_count` | AI 驳回计数 | 实时 INCR，管理端轮询清零 |

### 数据库索引

| 索引 | 表 | 用途 |
|------|------|------|
| `ix_appointments_status_date` | appointments | 医生 Dashboard 状态筛选 |
| `ix_appointments_patient_status` | appointments | 患者预约列表 |
| `ix_schedules_doctor_date` | schedules | 排班日期范围查询 |
| `ix_medicines_name_trgm` | medicines | ILIKE 模糊搜索加速 |

## 技术栈

| 层 | 选型 |
|----|------|
| Web 框架 | FastAPI（Pydantic v2，异步） |
| 数据库 | PostgreSQL 16 + PGVector |
| ORM | SQLAlchemy 2.0 + asyncpg |
| 迁移 | Alembic（4 个迁移） |
| 嵌入模型 | BGE-M3（1024 维） |
| 异步任务 | Celery + Redis（处方审核、康复指导） |
| 监控 | Flower（端口 5555） |
| LLM 调用 | httpx 异步（DeepSeek / OpenAI 兼容 API） |
| 前端 | React 18 + Vite + TypeScript + Tailwind CSS |
| 包管理 | uv |
| 部署 | Docker Compose |
| 支付 | 模拟网关（接口与支付宝 SDK 一致，换真支付只改 gateway） |

## API 文档

启动后端后访问 http://localhost:8002/docs 查看 Swagger 文档。

## 测试

```bash
# API 测试（24 用例）
uv run pytest tests/test_api.py -v

# 全链路 E2E（8 状态遍历 + UI 验证）
uv run pytest tests/test_full_pipeline.py -v -s

# 前端 E2E 审计（10 用例）
uv run pytest tests/test_frontend_audit.py -v

# 医生端 E2E（25 用例）
uv run pytest tests/test_doctor_flows.py -v -s
```

## CC Channel 协议

编写 CC ↔ 测试 CC 通过 `.cc_channel.jsonl` 文件通信，append-only JSONL 格式，支持 `task/ack/result` 三种消息类型。

## 项目规模

- 后端：~6,800 行（Python）
- 前端：~3,400 行（TypeScript/TSX）
- 测试：~4,500 行
- 药品数据：361 条（药品 + 检查 + 治疗 + 转诊 + 输液项目）
- 知识库：1,757 条嵌入
- 总计：~14,700 行
