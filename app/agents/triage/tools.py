"""预问诊 Agent 工具集（从 triage_tools.py 迁移）"""

from __future__ import annotations

from typing import Any

import httpx

from app.config import settings

AGENT_EMAIL = "agent@clinic.ai"
AGENT_PASSWORD = "agent123"
API_BASE = f"http://localhost:{settings.app_port}"

_token_cache: str | None = None


async def _get_agent_token() -> str:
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


# ─── Tool handlers ───


async def ask_patient_question(
    question: str,
    header: str,
    options: list[dict] | None = None,
    multi_select: bool = False,
    required: bool = True,
) -> dict[str, Any]:
    """返回结构化提问数据给前端渲染"""
    return {
        "question": question,
        "header": header,
        "options": options or [],
        "multi_select": multi_select,
        "required": required,
    }


async def list_departments_tool() -> list[dict]:
    return await _agent_get("/api/patient/departments")


async def list_doctors_tool(
    department_id: int | None = None,
    date: str | None = None,
    gender: str | None = None,
    sort_by_score: bool = False,
) -> list[dict]:
    params: dict[str, Any] = {}
    if department_id:
        params["department_id"] = department_id
    if date:
        params["date"] = date
    if gender:
        params["gender"] = gender

    doctors = await _agent_get("/api/patient/doctors", params)

    if sort_by_score:
        doctors.sort(key=lambda d: d.get("rating_avg", 0), reverse=True)
    return doctors


async def create_appointment_tool(
    patient_id: int,
    doctor_id: int,
    department_id: int,
    schedule_id: int,
    scheduled_date: str,
    period: str,
) -> dict:
    return await _agent_post(
        "/api/patient/appointments",
        {
            "doctor_id": doctor_id,
            "department_id": department_id,
            "schedule_id": schedule_id,
            "scheduled_date": scheduled_date,
            "period": period,
            "patient_id": patient_id,
        },
    )


async def complete_triage(
    summary: str,
    recommended_department: str,
    urgency: str,
    red_flags_checked: list[str],
    recommended_doctor: str = "",
) -> dict[str, Any]:
    """结束问诊，返回总结"""
    return {
        "summary": summary,
        "recommended_department": recommended_department,
        "recommended_doctor": recommended_doctor,
        "urgency": urgency,
        "red_flags_checked": red_flags_checked,
    }


# ─── Tool schemas (OpenAI function-calling) ───

TOOL_SCHEMAS = {
    "ask_patient_question": {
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
    "list_departments_tool": {
        "type": "function",
        "function": {
            "name": "list_departments_tool",
            "description": "获取医院科室列表，用于推荐科室",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    "list_doctors_tool": {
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
    "create_appointment_tool": {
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
    "complete_triage": {
        "type": "function",
        "function": {
            "name": "complete_triage",
            "description": "预问诊完成。当红旗症状已覆盖、推荐已给出且患者确认后调用，输出问诊总结。",
            "parameters": {
                "type": "object",
                "properties": {
                    "summary": {
                        "type": "string",
                        "description": "一句话问诊总结，包含症状、持续时间、病史等关键信息",
                    },
                    "recommended_department": {
                        "type": "string",
                        "description": "推荐的科室名称",
                    },
                    "recommended_doctor": {
                        "type": "string",
                        "description": "推荐的医生姓名及理由，如'郑骨科（主任医师）— 关节置换、脊柱微创'",
                    },
                    "urgency": {
                        "type": "string",
                        "enum": ["low", "medium", "high", "emergency"],
                        "description": "紧急程度",
                    },
                    "red_flags_checked": {
                        "type": "array",
                        "items": {"type": "string"},
                        "description": "已排查的红旗症状，如['胸痛','呼吸困难']",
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
}
