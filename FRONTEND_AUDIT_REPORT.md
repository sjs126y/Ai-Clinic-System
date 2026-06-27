# 前端全量审查报告

> 测试 CC 产出 | 2026-06-27 | 审查范围：16 个页面 + Layout + AuthContext + API 层

---

## 一、美观性评估

### 整体风格

现代极简医疗科技风。Tailwind 配色以 blue/gray 为主，浅蓝背景 + 白色卡片 + 圆角阴影，视觉层次清晰，无多余装饰。

### 分项评价

| 维度 | 评分 | 说明 |
|------|:--:|------|
| 配色 | ⭐⭐⭐⭐ | blue-50~700 + gray-50~800 体系，和谐统一。蓝色传递专业/信任感，符合医疗定位 |
| 间距 | ⭐⭐⭐⭐ | `gap-3/4/6` + `p-4/5/6` + `space-y-3/4/6`，呼吸感好，无拥挤 |
| 卡片设计 | ⭐⭐⭐⭐ | `rounded-2xl` 大圆角 + `shadow-sm/hover:shadow-md` + `border-gray-100`，悬浮层次感好 |
| 字体层级 | ⭐⭐⭐⭐⭐ | `text-2xl/bold` 标题 + `text-sm/medium` 正文 + `text-xs` 辅助，层级分明 |
| 交互反馈 | ⭐⭐⭐ | `hover:-translate-y-0.5`、`hover:shadow-lg`、颜色变化，有动效但偏克制 |
| 一致性 | ⭐⭐⭐⭐ | 全站统一的卡片风格、按钮圆角、状态标签体系。仅个别页面标题字号不一致 |

### 亮点

- **科室卡片**：emoji 图标 + hover 上浮动效 (`hover:-translate-y-0.5`)，视觉吸引力强
- **状态标签体系**：`StatusBadge.tsx` 集中管理 8 种状态的颜色映射，全局一致
- **审核结果页**：三色横幅（绿/黄/红）+ 三辩可展开面板，信息架构清晰
- **加载动画**：三点弹跳动画 + "AI 正在思考"文案，不枯燥
- **空状态**：emoji + 提示文案，不苍白（📋暂无预约、🏥暂无科室）

### 可提升

- **移动端**：导航栏无汉堡菜单，小屏下导航链接会挤变形
- **色板单一**：全站几乎只有 blue + gray，药品分类、紧急程度等高信息密度场景可以用更多颜色区分
- **无暗色模式**

---

## 二、逻辑/数据问题（严重）

### 1. AppointmentDetail — 状态时间线不完整

**文件**：`frontend/src/pages/patient/AppointmentDetail.tsx:24-31`

`STATUS_FLOW` 只定义了 6 个状态：CONFIRMED → IN_CONSULTATION → PRESCRIPTION_REVIEW → DISPENSING → DISPENSED → RECOVERY。但后端实际有 8 个状态（还缺 PENDING 和 TRIAGE）。刚预约完还没到 CONFIRMED 时，时间线显示异常。

### 2. Appointments — 取消后本地状态不一致

**文件**：`frontend/src/pages/patient/Appointments.tsx:134-136`

```ts
await patientApi.cancelAppointment(detail.id);
setDetail({ ...detail, status: "PENDING" });
```

取消成功后设置 `status="PENDING"`，但 `PENDING` 在 `filter(a => a.status !== "PENDING")` 中被过滤掉，取消后的卡片会从列表消失——但列表没有重新从 API 加载，如果加载失败则数据不一致。

### 3. Layout — 导航高亮不匹配子路由

**文件**：`frontend/src/components/Layout.tsx:44`

```ts
loc.pathname === l.to
```

精确匹配导致 `#/patient/appointments/123` 不会高亮"我的预约"。应改用 `startsWith` 或 `useMatch`。

### 4. DoctorDashboard — 操作后不刷新

**文件**：`frontend/src/pages/doctor/Dashboard.tsx:27-31`

`useEffect(load, [])` 空依赖数组，只在 mount 时加载一次。点击"开始看诊"后调用 `act()` → `load()`，但 `load()` 重新 set 了数据。**实际测试中这个工作是正常的**，但页面初始加载后无自动轮询，新患者预约后医生看不到，需手动刷新浏览器。

### 5. AdminDashboard — `<a href>` 导致整页重载

**文件**：`frontend/src/pages/admin/Dashboard.tsx:46-49`

```tsx
<a key={link.to} href={`#${link.to}`} ...>
```

使用原生 `<a>` 而非 React Router `<Link>`，点击后触发浏览器整页导航而非客户端路由。应改为 `<Link to={link.to}>`。

### 6. Triage — deptMap 竞态

**文件**：`frontend/src/pages/patient/Triage.tsx:22-28`

`deptMap` 通过异步请求加载，但 `complete` 类型的卡片在 `deptMap` 完成前就可能渲染。此时 `deptMap[deptName]` 为 `undefined`，导致卡片回退到"去科室列表预约"而非"进入XX选择医生"。

---

## 三、UI/UX 问题（中等）

### 7. 全局 — 无错误边界

任何 React 组件未捕获的异常会导致整页白屏。建议在 Layout 层加一个 ErrorBoundary。

### 8. 全局 — 无 404 页面

`App.tsx:50` 的 `*` 路由直接重定向到角色首页。用户访问不存在的 URL 时看不到"页面不存在"提示。

### 9. Login — 注册下拉有"医生"选项但后端不支持

`Login.tsx:53` 注册表单的 role select 包含 `doctor` 选项，但 `POST /api/auth/register` 允许任意 role，注册后的医生账号没有对应的 Doctor 记录，无法使用医生功能。

### 10. Departments — 无加载状态

`Departments.tsx` 没有 loading 状态，请求期间显示空网格，和"暂无科室"无法区分。

### 11. PrescriptionForm — 提交按钮反馈不够

`PrescriptionForm.tsx:198-203`：提交时只改文字"提交中..."，没有 spinner 或 disabled 样式变化。按钮仍是蓝色，用户可能重复点击。

### 12. ReviewResult — timer 泄漏

`ReviewResult.tsx:12-26`：PENDING 轮询用 `setTimeout` 递归。cleanup 中的 `clearTimeout(timer)` 只能清除最近的 timer，如果组件在 fetch 进行中卸载，回调中的 `setData` 会在卸载后执行。

### 13. Appointments — 消息颜色错误

`Appointments.tsx:54`：`msg` 始终用 `bg-green-50 text-green-700`（绿色=成功），但 `msg` 也用于显示失败消息（如"预约失败"）。

### 14. DoctorSchedules — 标题字号不一致

`DoctorSchedules.tsx:35`：标题用 `text-xl`，其他所有页面标题用 `text-2xl`。

### 15. DoctorDashboard — 无搜索/筛选

30+ 患者时无搜索框、无状态筛选、无日期范围。只能滚动查找。

---

## 四、功能缺失

### 16. AdminDoctors — 只有新增，无编辑/删除

医生列表只有"排班"按钮，无法编辑医生信息（职称、专长、科室变更）或删除离职医生。

### 17. AdminDoctors — 排班表单无验证

可以给过去的日期创建排班，可以创建重复的（同日期同时段）排班。前端和后端都缺少校验。

### 18. Login — 无"忘记密码"

### 19. 全局 — 无 401 统一处理

API 返回 401 时，各页面独立处理或无处理。没有全局拦截器跳转登录页。token 过期后用户看到空白或报错而非引导重新登录。

---

## 五、优化建议

### 20. DoctorList — N+1 查询

```ts
const results = await Promise.allSettled(
  docs.map(d => patientApi.getSchedules(d.id, { days: 7 }))
);
```

每个医生发一次请求查排班，8 个医生 = 8 次 HTTP 请求。建议后端在医生列表接口直接返回 `has_availability: boolean`，或加一个批量排班接口。

### 21. AppointmentDetail — 处方卡片信息不全

只展示了诊断和药品列表。建议加审核结果（通过/警告/驳回）、安全评分、Agent 互评摘要。

### 22. ReviewResult — Agent C 互评缺失

`ReviewResult.tsx:104-129` 的 Agent 互评卡只渲染了 agent_scores，通常只有 A 和 B 的互评数据。Agent C（裁判官）没有显示。

### 23. Triage — 无流式输出

LLM 响应慢时用户只能看到"AI 正在思考"+ 三个跳动的点。无打字机效果、无中间状态提示。配合非流式 API，体验可优化。

### 24. 医生端 Dashboard — 患者卡片太过紧凑

头像+5 种状态按钮+预问诊摘要+红旗标签+审核状态全塞在一张卡片里。可以适当折叠次要信息。

---

## 汇总

| 类别 | 数量 |
|------|:--:|
| 逻辑/数据问题 | 6 |
| UI/UX 问题 | 9 |
| 功能缺失 | 4 |
| 优化建议 | 5 |
| **总计** | **24** |

优先级建议：先修 #1~#6 逻辑问题 → 再补 #16~#19 功能缺失 → 最后优化 UI。
