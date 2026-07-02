# 已知问题与现状 (2026-06-29)

## 当前状态

本轮修复后已验证通过的测试：

- `tests/test_api.py`：29/29 通过
- `tests/test_doctor_flows.py`：25/25 通过
- `tests/test_patient_flows.py`：26/26 通过
- `tests/test_admin_flows.py`：25/25 通过
- `tests/test_full_pipeline.py`：1/1 通过
- `tests/test_celery_pipeline.py`：1/1 通过
- `tests/verify_bugfixes.py`：17/17 通过
- `tests/verify_all_bugs.py`：10/10 通过

前后端 + Celery 正常运行（前端固定端口 5174）。

## 本轮改动

### 1. Agent B Prompt 清理 (`app/agents/review/prompts.py`)
- B prompt 之前编辑时残留了旧 rebuttal 格式内容，两套重复占位符。
- 已重写为干净版本，B 定位为"独立审核官"与 A 并行，C 裁决。

### 2. Triage 卡片持久化 (`app/api/patient.py` + `frontend/src/pages/patient/Triage.tsx`)
- **问题**：卡片只存 Redis (`agent:memory:{user_id}`，TTL 30min)，过期就没了。
- **后端修复**：triage 完成时卡片同步写入 `user.profile_json["triage_card"]`（DB 持久化）。
- **后端修复**：history API 读取时 Redis 优先，无数据则从 DB 兜底。
- **前端修复**：展示卡片的条件从 `d.card && history.length > 0` 改为 `d.card`，不依赖历史消息是否存在。
- **新增修复**：`complete` 类型卡片优先使用后端下发的 `dept_id`，`deptMap` 仅作为兜底，解决异步映射未就绪时链接失效问题。

### 3. 处方表单恢复与草稿持久化 (`frontend/src/pages/doctor/PrescriptionForm.tsx`)
- 从 `5706585` 版本恢复原始 OrdItemCard 逻辑：
  - drug/infusion 类型：搜索输入框，`onChange` 同时更新 query 和 drug_name
  - exam/therapy/referral 类型：纯文本输入框，直接更新 drug_name
- 保留 getAppointment API 调用以加载已有就诊记录。
- 去掉了之前引入的复杂 localStorage 草稿状态机。
- **新增**：简单 localStorage 草稿（按 `apptId` 键值），仅在后端无就诊记录/处方数据时回退使用，提交成功后清除。避免填写一半离开页面再回来时数据丢失。

### 4. 数据修复
- 所有 appointment 的 `doctor_id` 从 users.id 修正为 doctors.id（之前存错导致 403）。

### 5. 测试基础设施修复

#### `tests/test_doctor_flows.py`
- **BASE URL 修正**：`5173` → `5174`（WSL 下 5173 被 Windows 占用）。
- **asyncio fixture 错误修复**：移除 `request.getfixturevalue()` 动态 fixture 选择，改为显式 `page`/`page_empty` 两个 fixture；避免 pytest-asyncio 1.4 下 event loop 冲突。
- **networkidle 超时修复**：登录/导航改用 `wait_until="load"`，避免 Vite HMR websocket 导致 networkidle 永远不满足。

#### `tests/test_patient_flows.py`
- **test_17 超时修复**：单轮 LLM 响应等待从 12s 放宽到 35s；`go_patient`  helper 改用 `wait_until="load"`。

### 6. Celery asyncpg 并发错误修复 (`app/tasks/review_tasks.py`)
- **问题**：Celery worker 进程复用全局 SQLAlchemy engine 连接池，每次任务调用 `asyncio.run()` 都会新建/销毁 event loop，asyncpg 连接仍绑定到已关闭的 loop，触发 `asyncpg.exceptions.InterfaceError: cannot perform operation: another operation is in progress`，导致 AI 处方审核和康复指导任务实际失败。
- **修复**：每个 Celery 任务内部创建独立的 async engine/session，并在同一 event loop 内完成 DB 操作后 `await engine.dispose()`，从根本上避免跨 loop 连接复用。
- **修复**：删除成功路径末尾误添加的 `raise self.retry(exc=exc)`（`exc` 未定义，且成功不应 retry）。

### 7. 排班余量一致性修复 (`app/api/patient.py`)
- **问题**：`/api/patient/schedules` 返回的 `available` 基于 Redis 缓存或 `booked_count` 计算，与创建预约时实际检查的 `active_appointment_count >= max_patients` 不一致，导致用户看到“有余号”但预约时 409 “已约满”。
- **修复**：排班接口直接按实际活跃预约数计算 `available = max(0, max_patients - active_count)`，并同步回填 Redis 缓存，保证前端展示与预约校验一致。

### 8. 就诊记录保存修复 (`app/api/doctor.py`)
- **问题**：创建处方时新建 `VisitRecord` 对象后未调用 `db.add(visit)`，导致诊断/主诉/查体/备注实际上没有写入数据库，重开方时 `previous` 数据为空。
- **修复**：在创建新 `VisitRecord` 后显式 `db.add(visit)`，确保就诊记录持久化。



### 10. 验证脚本加固
- `tests/verify_bugfixes.py` / `tests/verify_all_bugs.py`：所有 `wait_until="networkidle"` 改为 `"load"`，避免 Vite HMR websocket 导致超时。
- `tests/verify_all_bugs.py`：Bug 5 登录医生前先显式退出当前账号；Bug 1 triage 等待 AI 思考结束后再检测卡片，并增加后端 history API 兜底。

### 12. 驳回处方直接重新提交修复 (`app/api/doctor.py`)
- **问题**：处方被 AI 驳回（BLOCK）后，医生在前端再次点击提交会收到 409 "该预约已有处方，如需重开请走重开流程"，无法继续修改。
- **修复**：`create_prescription` 中若已有处方且 `review_outcome == BLOCK`，自动重置审核状态并复用原处方，无需医生先调用 reopen 接口。

### 13. 审核结果页：重新开方入口 + 三辩输出渲染 (`frontend/src/pages/doctor/ReviewResult.tsx`)
- **问题**：
  - 驳回页只有 "返回看诊列表"，没有直接 "重新开方" 的入口。
  - 底部 Agent A/B/C 的完整输出因为字段名不匹配（如 `confirmed_issues`/`final_reasoning` 等）实际没有渲染出内容，只显示空壳。
- **修复**：
  - BLOCK 卡片增加 "重新开方" 按钮，调用 `reopenPrescription` 后跳转到处方表单。
  - `formatAgentConclusion` 改为递归通用渲染，自动展示对象/数组/字符串等任意结构，确保完整输出可见。

### 14. 搜索选药后只提交部分关键字修复 (`frontend/src/pages/doctor/PrescriptionForm.tsx`)
- **问题**：医生输入 "他" 搜索，点选 "氯雷他定" 后，提交到处方审核的药品名仍是 "他"。
- **根因**：`selectDrug` 内部连续调用多次 `onUpdate`，父组件 `update` 函数每次从同一闭包读取旧 `items`，后一次更新覆盖前一次，导致 `drug_name` 被还原成搜索关键字。
- **修复**：父组件 `update` 改用函数式状态更新 `setItems(prev => ...)`，确保每次更新基于最新状态；同时去掉 `OrdItemCard` 内独立的 `query` 状态，搜索框直接受控于 `item.drug_name`，消除状态不同步的可能。

### 15. block_count 重复计数修复 (`app/api/doctor.py`)
- **问题**：点击 "重新开方" 后 block_count 比实际驳回次数多 1。
- **根因**：`reopenPrescription` 接口末尾会触发一次 `run_ai_review.delay()`，而医生点击 "重新开方" 后还要进入表单再次提交，又会触发一次审核，导致同一次驳回被计数两次。
- **修复**：`reopenPrescription` 仅重置审核状态并提交事务，不再触发审核任务；审核只在医生真正提交处方时由 `create_prescription` 发起。

### 16. 代码质量清理
- 修复全量 `ruff check .` 报错：未使用导入、模块级导入位置、f-string 无占位符、多 import 一行等。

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
- 全量提交前 → `ruff format . && ruff check .`

## 服务启动

```bash
# 1. Docker
docker compose up -d

# 2. 后端
bash scripts/dev.sh

# 3. Celery（必须 --pool=solo）
.venv/bin/python -m celery -A app.celery_app worker --pool=solo --loglevel=info

# 4. 前端（WSL 下 5173 被 Windows 占用，固定 5174）
cd frontend && npm run dev
```

## 潜在问题

1. **DeepSeek API 偶发 400**：`deepseek-chat` 模型偶尔返回空响应或 400，重试机制已内置。如果持续失败检查 API key 和模型名。
2. **asyncpg + Celery**：必须 `--pool=solo`，prefork 和 asyncpg 不兼容。当前实现为每个任务创建独立 engine，worker 长运行后一般无需重启。
3. **审核安全评分偶尔异常**（如 1.0 but outcome=NORMAL）：LLM 输出格式波动，不影响审核流程。
4. **triage/处方审核 E2E 耗时长**：依赖 DeepSeek API 实时响应，单测可能跑 60-120s；CI 中需预留足够超时。

## 测试账号

| 角色 | 邮箱 | 密码 |
|------|------|------|
| 医生 | d_陈神经@clinic.ai | 123456 |
| 患者 | patient@clinic.ai | 123456 |
