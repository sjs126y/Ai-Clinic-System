"""
AI 预问诊 Agent 工具集

每个工具都是一个 Python 函数，内部通过 httpx 调本地 REST API。
Agent 持有自己的 JWT，和普通用户调同一套接口。
"""

from __future__ import annotations

from typing import Any

import httpx

from app.config import settings

AGENT_EMAIL = "agent@clinic.ai"
AGENT_PASSWORD = "agent123"
API_BASE = f"http://localhost:{settings.app_port}"

_token_cache: str | None = None


async def _get_agent_token() -> str:
    """获取或刷新 Agent JWT"""
    global _token_cache
    if _token_cache:
        return _token_cache

    async with httpx.AsyncClient() as client:
        resp = await client.post(
            f"{API_BASE}/api/auth/login",
            json={"email": AGENT_EMAIL, "password": AGENT_PASSWORD},
        )
        resp.raise_for_status()
        data = resp.json()
        _token_cache = data["access_token"]
        return _token_cache


async def _agent_get(path: str, params: dict | None = None) -> dict:
    token = await _get_agent_token()
    async with httpx.AsyncClient() as client:
        resp = await client.get(
            f"{API_BASE}{path}",
            params=params or {},
            headers={"Authorization": f"Bearer {token}"},
        )
        resp.raise_for_status()
        return resp.json()


async def _agent_post(path: str, body: dict) -> dict:
    token = await _get_agent_token()
    async with httpx.AsyncClient() as client:
        resp = await client.post(
            f"{API_BASE}{path}",
            json=body,
            headers={"Authorization": f"Bearer {token}"},
        )
        resp.raise_for_status()
        return resp.json()


# ─── Tool: collect_patient_info ───
# 预编排的固定流程，采集患者基础信息

PATIENT_INFO_QUESTIONS = [
    {"key": "age", "question": "请问您的年龄？", "type": "text"},
    {
        "key": "gender",
        "question": "请问您的性别？",
        "type": "select",
        "options": ["男", "女", "其他"],
    },
    {
        "key": "allergies",
        "question": "您有过敏史吗？对什么过敏？（如无请填'无'）",
        "type": "text",
    },
    {
        "key": "chronic_conditions",
        "question": "您有慢性病吗？（如高血压、糖尿病等，如无请填'无'）",
        "type": "text",
    },
    {
        "key": "current_meds",
        "question": "您目前在服用什么药物？（如无请填'无'）",
        "type": "text",
    },
]


async def collect_patient_info(patient_id: int) -> dict[str, Any]:
    """返回需要采集的基础信息问题列表，由前端展示给患者"""
    # 在实际流程中，这里会先查患者是否已有 profile
    # 如果有则跳过已采集的字段
    return {"questions": PATIENT_INFO_QUESTIONS}


async def save_patient_profile(patient_id: int, profile: dict) -> dict[str, Any]:
    """保存患者基础信息到 User.profile_json"""
    from app.database import async_session
    from sqlalchemy import select
    from app.models.user import User

    async with async_session() as db:
        result = await db.execute(select(User).where(User.id == patient_id))
        user = result.scalar_one_or_none()
        if user:
            user.profile_json = profile
            user.gender = profile.get("gender")
            await db.commit()
    return {"status": "ok"}


# ─── Tool: list_departments ───


async def list_departments_tool() -> list[dict]:
    """获取科室列表"""
    return await _agent_get("/api/patient/departments")


# ─── Tool: list_doctors ───


async def list_doctors_tool(
    department_id: int | None = None,
    date: str | None = None,
    gender: str | None = None,
    sort_by_score: bool = False,
) -> list[dict]:
    """
    获取医生列表。
    AI 可以指定 sort_by_score=True 按隐藏分排序。
    """
    params: dict[str, Any] = {}
    if department_id:
        params["department_id"] = department_id
    if date:
        params["date"] = date
    if gender:
        params["gender"] = gender

    # sort_by_score 通过 query param 传给后端
    doctors = await _agent_get("/api/patient/doctors", params)

    if sort_by_score:
        # 患者端 API 不返回 rating_avg，这里需要额外获取
        # 简化：调医生端或直接用 score 排序
        # 当前从返回数据中排序（我们给患者端加了隐藏逻辑）
        doctors.sort(key=lambda d: d.get("rating_avg", 0), reverse=True)

    return doctors


# ─── Tool: create_appointment ───


async def create_appointment_tool(
    patient_id: int,
    doctor_id: int,
    department_id: int,
    schedule_id: int,
    scheduled_date: str,
    period: str,
) -> dict:
    """AI 帮患者创建预约"""
    return await _agent_post(
        "/api/patient/appointments",
        {
            "doctor_id": doctor_id,
            "department_id": department_id,
            "schedule_id": schedule_id,
            "scheduled_date": scheduled_date,
            "period": period,
        },
    )


# ─── Tool definitions for DeepSeek function-calling ───

TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "ask_patient_question",
            "description": "向患者提问。用于追问症状细节（部位、时长、病史、红旗症状等）。支持多选和自定义输入。",
            "parameters": {
                "type": "object",
                "properties": {
                    "question": {"type": "string", "description": "问题内容"},
                    "header": {
                        "type": "string",
                        "description": "问题分类标签，如'部位''时长''病史'",
                    },
                    "options": {
                        "type": "array",
                        "items": {
                            "type": "object",
                            "properties": {
                                "label": {"type": "string", "description": "选项标签"},
                                "description": {
                                    "type": "string",
                                    "description": "选项说明",
                                },
                            },
                            "required": ["label"],
                        },
                        "description": "可选选项列表，空数组表示自由文本",
                    },
                    "multi_select": {"type": "boolean", "description": "是否允许多选"},
                    "required": {"type": "boolean", "description": "是否必须回答"},
                },
                "required": ["question", "header", "options"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_departments_tool",
            "description": "获取医院科室列表，用于推荐科室",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_doctors_tool",
            "description": "获取医生列表，可按科室、日期、性别筛选。AI 可指定 sort_by_score=true 按评分排序。",
            "parameters": {
                "type": "object",
                "properties": {
                    "department_id": {"type": "integer", "description": "科室ID"},
                    "date": {"type": "string", "description": "日期 YYYY-MM-DD"},
                    "gender": {
                        "type": "string",
                        "enum": ["M", "F"],
                        "description": "性别筛选",
                    },
                    "sort_by_score": {
                        "type": "boolean",
                        "description": "是否按评分排序（仅AI可用）",
                    },
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "create_appointment_tool",
            "description": "为患者创建预约。调用前必须已和患者确认科室、医生、日期和时段。",
            "parameters": {
                "type": "object",
                "properties": {
                    "patient_id": {"type": "integer"},
                    "doctor_id": {"type": "integer"},
                    "department_id": {"type": "integer"},
                    "schedule_id": {"type": "integer"},
                    "scheduled_date": {
                        "type": "string",
                        "description": "日期 YYYY-MM-DD",
                    },
                    "period": {"type": "string", "enum": ["AM", "PM"]},
                },
                "required": [
                    "patient_id",
                    "doctor_id",
                    "department_id",
                    "schedule_id",
                    "scheduled_date",
                    "period",
                ],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "complete_triage",
            "description": "预问诊完成。当红旗症状已覆盖、推荐已给出且患者确认后调用，输出问诊总结。",
            "parameters": {
                "type": "object",
                "properties": {
                    "summary": {"type": "string", "description": "问诊总结"},
                    "recommended_department": {
                        "type": "string",
                        "description": "推荐的科室名称",
                    },
                    "recommended_doctor": {
                        "type": "string",
                        "description": "推荐的医生姓名",
                    },
                    "urgency": {
                        "type": "string",
                        "enum": ["low", "medium", "high", "emergency"],
                        "description": "紧急程度",
                    },
                    "red_flags_checked": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "已核查的红旗症状",
                    },
                },
                "required": [
                    "summary",
                    "recommended_department",
                    "urgency",
                    "red_flags_checked",
                ],
            },
        },
    },
]
