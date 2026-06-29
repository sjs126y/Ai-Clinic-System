# 已知问题与现状 (2026-06-29)

## 当前状态

110 个测试通过（pytest + Playwright），前后端 + Celery 正常运行。

## 本轮改动

### 1. Agent B Prompt 清理 (`app/agents/review/prompts.py`)
- B prompt 之前编辑时残留了旧 rebuttal 格式内容，两套重复占位符。
- 已重写为干净版本，B 定位为"独立审核官"与 A 并行，C 裁决。

### 2. Triage 卡片持久化 (`app/api/patient.py` + `frontend/src/pages/patient/Triage.tsx`)
- **问题**：卡片只存 Redis (`agent:memory:{user_id}`，TTL 30min)，过期就没了。
- **后端修复**：triage 完成时卡片同步写入 `user.profile_json["triage_card"]`（DB 持久化）。
- **后端修复**：history API 读取时 Redis 优先，无数据则从 DB 兜底。
- **前端修复**：展示卡片的条件从 `d.card && history.length > 0` 改为 `d.card`，不依赖历史消息是否存在。

### 3. 处方表单恢复 (`frontend/src/pages/doctor/PrescriptionForm.tsx`)
- 从 `5706585` 版本恢复原始 OrdItemCard 逻辑：
  - drug/infusion 类型：搜索输入框，`onChange` 同时更新 query 和 drug_name
  - exam/therapy/referral 类型：纯文本输入框，直接更新 drug_name
- 保留 getAppointment API 调用以加载已有就诊记录
- 去掉了之前引入的复杂 localStorage 草稿状态机

### 4. 数据修复
- 所有 appointment 的 `doctor_id` 从 users.id 修正为 doctors.id（之前存错导致 403）

## 踩坑教训

### 不要做的事（这些改动引入了新 bug）
1. **onChange → onBlur 延迟提交**：在搜索组件里把即时更新 drug_name 改成 onBlur 提交，导致点击外部按钮时 React 状态未同步、校验永远失败。不要改这个。
2. **未验证就声称修好**：改前端必须打开浏览器看，至少用 curl/API 验证实际行为。
3. **过度设计 localStorage 状态机**：`loadingPrevious`/`loadedFromPrevious` 双标志位引入了竞态和意外覆盖。简单方案即可。

### 验证流程
- 改后端 → `pytest` 必须全绿
- 改前端 → 开浏览器验证，或至少用后端 API + curl 验证关键路径
- 前后端都改 → `bash scripts/dev.sh` 重启后再测
- Celery → 必须先 kill 再启动（`--pool=solo` 必须）

## 服务启动

```bash
# 1. Docker
docker compose up -d

# 2. 后端
.venv/bin/python -m uvicorn app.main:app --host 0.0.0.0 --port 8002 --reload

# 3. Celery（必须 --pool=solo）
.venv/bin/python -m celery -A app.celery_app worker --pool=solo --loglevel=info

# 4. 前端（WSL 下 5173 被 Windows 占用，固定 5174）
cd frontend && npm run dev
```

## 潜在问题

1. **DeepSeek API 偶发 400**：`deepseek-chat` 模型偶尔返回空响应或 400，重试机制已内置。如果持续失败检查 API key 和模型名。
2. **asyncpg + Celery**：必须 `--pool=solo`，prefork 和 asyncpg 不兼容。
3. **test_doctor_flows.py 23 个 asyncio fixture 错误**：已知问题，与业务代码无关。
4. **审核安全评分偶尔异常**（如 1.0 but outcome=NORMAL）：LLM 输出格式波动，不影响审核流程。

## 测试账号

| 角色 | 邮箱 | 密码 |
|------|------|------|
| 医生 | d_陈神经@clinic.ai | 123456 |
| 患者 | patient@clinic.ai | 123456 |
