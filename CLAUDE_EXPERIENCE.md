# Claude Experience — 踩坑记录

> 每条记录必须有：**症状 → 根因 → 规则**。规则是可执行的，不是"下次注意"。

---

## 1. redis-py 8.x 与 Celery/kombu 不兼容

**日期**: 2026-06-27

**症状**: Celery worker 启动后报 `unknown command HELLO`，无法连接 Redis（7.4.9）。

**根因**: `redis-py 8.0.1` 默认使用 RESP3 协议握手，`kombu 5.6.2` 未适配。`uv add celery` 自动拉入了最新版 redis-py。

**修复**: `uv add 'redis>=7.0,<8.0'` 锁定 redis-py 在 7.x。

**规则**:
- 安装新依赖前先检查其依赖链的版本兼容性
- 装完立刻 `import` 测一遍，不要等到跑 worker 才发现
- Celery 生态系统保守，不要追最新版 redis-py

---

## 2. Python 包名 `app` 与 Celery 实例名冲突

**日期**: 2026-06-27

**症状**: `celery -A app.celery_app worker` 报 `Module 'app.celery_app' has no attribute 'celery'`。

**根因**: 项目包名叫 `app/`，Celery 实例也命名为 `app`。`from app.celery_app import app` 时 Python 优先解析包名，拿到的是 `<module 'app'>` 而不是 Celery 实例。

**修复**: Celery 实例改名为 `celery`：`celery = Celery(...)`。任务模块用 `from app.celery_app import celery as app` 保持装饰器兼容。

**规则**:
- Celery 实例名永远不要和项目包名同名
- 建议命名为 `celery` 或 `celery_app`，不要用 `app`

---

## 3. Celery autodiscover_tasks 比显式 import 差

**日期**: 2026-06-27

**症状**: Celery worker 启动了但 `[tasks]` 为空，任务发到 Redis 但无人消费。

**根因**: `app.autodiscover_tasks(["app.tasks"])` 在某些包结构下扫描失败，静默跳过，不报错。

**修复**: 在 `celery_app.py` 末尾显式 `import app.tasks.review_tasks`，确保 `@app.task` 装饰器被执行。

**规则**:
- 不要信任 `autodiscover_tasks`，显式 import 任务模块
- Celery worker 启动后检查 `[tasks]` 是否列出所有预期任务

---

## 4. Celery worker 僵尸进程抢占任务

**日期**: 2026-06-27

**症状**: 新 worker 已启动、Redis 已连接、任务已发送（有 task ID），但永远不被执行。

**根因**: 之前启动的 Celery worker（旧代码、旧名称）没被 kill，仍然连着 Redis。新任务被旧 worker 抢占后无法执行（旧 worker 没注册新任务）。

**诊断**: `netstat -ano | grep 6379 | grep ESTABLISHED` 看到大量 PID 连着 Redis，`docker exec redis redis-cli CLIENT LIST` 也能看到多个 celery 连接。

**修复**: `taskkill /F /PID <all_old_pids>` 杀光所有旧 worker，重启新 worker 用唯一 `-n` 名字。

**规则**:
- 每次启动 Celery worker 必须用唯一的 `-n` 名字
- 重启前先 `taskkill` 旧进程
- 任务发送后等 5 秒没反应，立刻查 `[tasks]` 和 worker 日志

---

## 5. `asyncio.ensure_future` 不是生产方案

**日期**: 2026-06-26

**症状**: 医生开处方后 AI 审核不执行，`review_detail` 永远为 null，没有任何错误日志。

**根因**: `asyncio.ensure_future(_run_ai_review_standalone(...))` 创建的后台任务被事件循环静默丢弃。uvicorn 单 worker 下，某些条件下 ensure_future 不会真正执行。即使执行了，进程重启任务全丢。

**修复**: 换成 Celery 任务队列：`run_ai_review.delay(prescription_id)` — 持久化到 Redis、失败重试 3 次、Flower 面板可监控。

**规则**:
- 任何后台任务不能依赖 `asyncio.ensure_future` 或 `create_task`
- 后台任务 = 消息队列，没有第二条路
- 任务必须有持久化 + 重试 + 超时 + 日志

---

## 6. SQLAlchemy async `joinedload` 集合必须加 `.unique()`

**日期**: 2026-06-26

**症状**: `GET /api/doctor/appointments` 返回 500，日志 70 个 `ResponseValidationError: MissingGreenlet`。

**根因**: `joinedload` 加载一对多关系（如 `Appointment.prescription.items`）时，SQLAlchemy 生成笛卡尔积行。`scalars().all()` 或 `scalar_one()` 不调用 `.unique()` 会触发 lazy load，在 async 上下文丢失 greenlet。

**修复**: 所有带集合 `joinedload` 的查询结果调用 `.unique()` 再取数据。

**规则**:
- `joinedload(集合关系)` → 必须 `.unique().scalars().all()` 或 `.unique().scalar_one()`
- `joinedload(单值关系)` → 不需要 `.unique()`
- 新增 GET 端点后立刻 curl 验证，不等前端来测

---

## 7. DeepSeek 返回字符串类型数值

**日期**: 2026-06-26

**症状**: AI 审核完成但数据库写入报错 `DataError: invalid input for query argument $3: '9' (must be real number, not str)`。

**根因**: DeepSeek 的 JSON 输出中 `safety_score: "9"`、`hit_rate: "0"` 全是字符串。SQLAlchemy 的 `FLOAT` 列不接受字符串。

**修复**: 所有 LLM 输出的数值字段加 `float()` 转换：`float(result["safety_score"])`，`float(s.get("hit_rate", 0))`。

**规则**:
- LLM 输出的 JSON 字段类型不可信，数值全部 `float()` 包裹
- 审核管线写入 DB 前加类型断言，不要依赖 Pydantic 自动转换

---

## 8. ReviewAdapter 写"并行"但代码是串行

**日期**: 2026-06-27

**症状**: AI 审核耗时 ~60s，注释写"并行"但实测串行。

**根因**: `adapter.py` 注释 `# 4. 互评（并行）` 后面是 `await A; await B` 两个串行调用。Agent C 和互评也没有并行。

**修复**: A+B 用 `asyncio.gather` 并行，C 和互评用 `gather` 并行。5 次串行→3 次串行，60s→15s。

**规则**:
- 看到注释写"并行"当场验证是不是真的 `gather`
- 无依赖的 LLM 调用默认并行，有依赖的写清楚依赖链
- 跑完后用 `pytest --durations=10` 验证耗时

---

## 9. 独立 API 端点不测，等全链路跑到才暴露

**日期**: 2026-06-26

**症状**: `GET /api/doctor/appointments` 500、`GET /api/patient/medicines?search=阿莫` 返回 0 结果，都是用户在前端用的时候才发现。

**根因**: 开发时只跑了全链路 E2E，没有逐条 curl 验证每个端点。新增的药品搜索 API 数据库表还是空的。

**修复**: 建立 `.cc_test_spec.json` 测试清单，每条新端点独立 curl 验证。补了 36 条药品种子数据。

**规则**:
- 新增端点 → 立即独立 curl 验证，不等 UI 流程
- `.cc_test_spec.json` 是强制清单，不能跳过
- 每次修 bug 后跑清单上所有涉及的端点

---

## 10. 多 Agent 协作方案讨论过度

**日期**: 2026-06-26

**症状**: 花 3 小时讨论"小马如何指挥多个 CC"，写了 coordinator.py、cc.sh、cc_sessions.json、安装了 claude-agent-sdk，最后全删了。

**根因**: 问题没有先搞清楚最简单方案能不能用。`claude --resume` 一条命令就能搞定的事，我们设计了一整套 SDK 架构。

**修复**: 回到最简方案 —— `.cc_channel.json` 文件通道，两个 CC 通过 JSON 文件通信，零依赖。

**规则**:
- 讨论新方案前，先确认最简单方案（一条命令/一个文件）是否满足需求
- 论证阶段不超过 15 分钟，超时直接试验最简方案
- 装过的包如果没用上，立即卸载（`claude-agent-sdk` 已卸载）

---

## 11. Hermes VIRTUAL_ENV 环境变量污染

**日期**: 2026-06-26

**症状**: 在 ai-clinic 项目目录下跑 `python xxx.py` 时，Python 实际用的是 `D:\Develop\hermes\.venv` 的包，httpx SSL 报错，包导入失败。

**根因**: Hermes 安装脚本把 `D:\Develop\hermes\.venv\Scripts` 写入了 Windows 系统 PATH 用户环境变量。`VIRTUAL_ENV` 环境变量也被设为 hermes 的路径。

**修复**: 用 PowerShell 删掉 `D:\Develop\hermes\.venv\Scripts` 从用户 PATH。`cc.sh` 里加了 `unset VIRTUAL_ENV`。

**规则**:
- 启动项目前检查 `echo $VIRTUAL_ENV`，不是项目 .venv 就 unset
- 系统 PATH 里不要放 venv/Scripts 目录
- `uv run python` 不可靠时直接用 `.venv/Scripts/python.exe`

---

## 12. `apt list --installed` 在 Docker 容器中不可用

**日期**: 2026-06-26

**症状**: `docker exec ai-clinic-redis-1 apt list --installed | grep redis` 返回空，以为容器里没有 Redis。

**根因**: Docker 镜像基于 Alpine，用 `apk` 而不是 `apt`。而且 `redis-cli --version` 可以直接在容器里查看 Redis 版本。

**修复**: 用 `docker exec <container> redis-cli --version`。

**规则**:
- Docker 容器里查信息优先用目标工具自己的 `--version` 或 `info`
- 不要假设容器用 apt，alpine 用 apk

---

## 13. Triage 卡片刷新丢失

**日期**: 2026-06-25

**症状**: AI 预问诊完成后卡片正常显示，刷新页面或切到其他页面再回来，卡片消失。

**根因**: 卡片数据存在独立 Redis key 中，前端 `deptMap` 异步加载时序问题导致 `dept_id` 为 undefined，卡片链接无效被隐藏。

**修复**: 卡片数据嵌入 conversation history 末尾（`{"role": "system", "card": json.dumps(card_data)}`），`dept_id` 服务端解析、不再依赖前端 deptMap。`get_display_history()` 从 history 中提取卡片和消息分别返回。

**规则**:
- 刷新能丢的状态不要存——嵌入到不会丢的地方
- 前端异步加载的映射表不要参与关键渲染逻辑，服务端解析好再下发

---

## 14. DeepSeek 拒绝畸形 tool_calls 历史

**日期**: 2026-06-25

**症状**: 预问诊多轮对话后 DeepSeek 返回 400，后续消息全部被拒。

**根因**: Redis 中存储的对话历史包含不完整的 `tool_calls`（工具被调用但结果未追加），DeepSeek API 要求 user/assistant/tool 角色严格交替，畸形历史触发 400。

**修复**: `Harness._strip_dangling_tool_calls()` — 保存前过滤掉没有对应 tool result 的 assistant tool_call 消息。`get_display_history()` 过滤 system/tool/tool_calls 只展示对话。

**规则**:
- LLM API 的 message 格式有严格的 role 交替规则，保存历史前必须验证
- 任何 filter/strip 逻辑要在 save 时执行，不要在 load 时
- 加上 TTL（15min inactivity）自动清除过期历史防累积

---

## 15. 系统提示词在对话历史中重复累积

**日期**: 2026-06-25

**症状**: 10 轮预问诊对话的 Redis 历史中包含 10 条 system 消息，上下文爆炸。

**根因**: `Harness._build_messages()` 每次在 history 前 prepend system prompt（tool schemas + role instructions），然后把完整 messages 存入 Redis。下次 load 后再次 prepend → 滚雪球。

**修复**: 保存前 `messages = [m for m in messages if m.get("role") != "system"]` 剔除系统消息。加载时只在开头加一次。

**规则**:
- 系统提示词永远不存入对话历史
- save → strip，load → prepend，保证单次且最新

---

## 16. Doctor API 泄露 password_hash

**日期**: 2026-06-25

**症状**: `GET /api/doctor/appointments` 返回数据中包含 `password_hash` 字段。

**根因**: 路由装饰器没有指定 `response_model`，FastAPI 直接把 SQLAlchemy 查出的 User 对象所有字段序列化返回。

**修复**: 加 `response_model=list[AppointmentDetailOut]`，Pydantic schema 控制输出字段。

**规则**:
- 所有 GET 端点必须有 `response_model`，不能裸返回 ORM 对象
- PR review 时检查每个新端点的返回字段

---

## 17. PostgreSQL date 列不接受 isoformat 字符串

**日期**: 2026-06-25

**症状**: `Schedule.date >= '2026-06-25'` 报 `operator does not exist: date >= character varying`。

**根因**: asyncpg 驱动的 `date` 列要求 Python `datetime.date` 对象，不接受字符串。

**修复**: `date.isoformat()` 是不行的，要传 `datetime.date.today()` 对象。

**规则**:
- asyncpg 的 date/time 列严格类型检查，不要传字符串
- 比较日期用 Python `date` 对象，不要字符串拼接 SQL

---

## 18. HashRouter 下 query params 不可用字符串模板

**日期**: 2026-06-25

**症状**: 医生列表页点击"预约"按钮，URL 参数丢失，目标页面拿不到 doctor_id。

**根因**: React Router HashRouter 下，`createSearchParams` + object form `to` 传参在部分场景不生效。

**修复**: 直接用简单字符串模板 URL：`/patient/appointments?doctor=${id}&dept=${deptId}`，不用 `createSearchParams` 包装。

**规则**:
- HashRouter 下链接参数用字符串模板，不用 createSearchParams
- 切换页面后立即 `console.log(url)` 验证参数传递

---

## 19. AuthContext 鉴权异步导致的登录跳转闪烁

**日期**: 2026-06-25

**症状**: 刷新页面时短暂跳转到登录页再跳回来，用户体验很差。

**根因**: AuthContext 初始化时 `user` 为 null，`useEffect` 中的鉴权是异步的。ProtectedRoute 在 user 为 null 时立即判断为"未登录"，跳转 /login。

**修复**: 加 `loading` 状态，AuthContext 初始化期间 `loading=true`，ProtectedRoute 显示加载中而不是跳转。

**规则**:
- 异步鉴权必须有三态：loading / authenticated / unauthenticated
- 不能在 loading 阶段做任何路由决策

---

## 20. `uv add` vs `uv pip install` 区别

**日期**: 2026-06-27

**症状**: 用 `pip install redis==7.4.1` 降级 redis-py 后，跑 `uv add celery` 又把 redis 自动升级回 8.0.1。Celery 连接又崩。

**根因**: `uv add` 会重新解析依赖树，如果 pyproject.toml 中没有锁死 redis 版本，uv 会升级到最新兼容版本。`uv pip install` 只是临时安装，不改 pyproject.toml。

**修复**: 用 `uv add 'redis>=7.0,<8.0'` 把版本锁写入 pyproject.toml。新包用 `uv add` 而不是 `pip install`。

**规则**:
- **永远用 `uv add` 装新包**（写入 pyproject.toml + uv.lock）
- `uv pip install` 只用于临时调试，不持久化
- 降级包用 `uv add 'pkg>=min,<max'` 显式锁版本

---

## 21. `uv run python` 在 WSL 下不可靠

**日期**: 2026-06-26

**症状**: WSL 终端中 `uv run python xxx.py` 经常走错 venv，用到系统 Python 或 hermes 的 venv。

**根因**: WSL 终端默认设置了 `VIRTUAL_ENV=D:\Develop\hermes\.venv`，uv 检测到 VIRTUAL_ENV 后优先使用它，忽略项目 .venv。

**修复**: 用项目 `.venv/Scripts/python.exe` 的绝对路径，不依赖 uv 自动选环境。

**规则**:
- WSL 下永远用 `.venv/Scripts/python.exe xxx.py`，不用 `uv run python`
- 环境变量 `VIRTUAL_ENV` 优先检查

---

## 22. BGE 同步调用伪装成 async

**日期**: 2026-06-27

**症状**: 两个处方并发审核时，BGE 编码互相阻塞，审核耗时远超预期。

**根因**: `app/rag/embedding.py` 的 `encode_dense()` 和 `rerank()` 都是 `async def` 但内部 `model.encode()` 是纯同步调用，没有 `await`。注释说"asyncio.to_thread 会丢 MissingGreenlet"，但这只影响 DB 操作，BGE 纯 CPU 计算不受影响。

**修复**: 改用 `await asyncio.to_thread(model.encode, ...)` 把编码扔进线程池。Reranker 同理。

**规则**:
- `async def` 里没有 `await` 就是假的异步
- 纯 CPU 计算用 `asyncio.to_thread` 不丢 greenlet，只有 DB 操作需要 greenlet
- 注释的假设要验证，不是拿来当免死金牌

---

## 23. Coordinator SDK 方案讨论过度，码未写先设计

**日期**: 2026-06-26

**症状**: 花 3 小时讨论并编写 coordinator.py + cc.sh + cc_sessions.json（SDK 多 Agent 协调方案），最后全部删除，因为 `claude --resume` 一行命令就能搞定。

**根因**: 复杂方案在没有验证最简方案前就开始设计。装了 `claude-agent-sdk`，写了完整 CLI 工具，但其实只需要 `claude --resume -p "任务"`。

**修复**: 全部删除，改用 `.cc_channel.json` 文件通道。

**规则**:
- 新需求前先问：用现有 CLI 命令/文件能不能搞定？
- 讨论时间超过 15 分钟还没结论 = 方向错了，先试最简方案
- 装了又没用的包立刻卸载，别留垃圾

---

## 24. 预约重复错误消息泛化

**日期**: 2026-06-25

**症状**: 患者预约时所有错误都显示"预约失败，可能已约满"，实际原因可能是"该时段已约""该医生已有进行中预约"等。

**根因**: 前端 `catch` 块用泛化消息覆盖了后端返回的真实 `detail`。

**修复**: `e.response.data.detail` 显示后端真实错误消息。

**规则**:
- API 错误消息展示后端返回的 detail，不要前端自己编
- 409/400/404 分别对应不同的用户操作指引
