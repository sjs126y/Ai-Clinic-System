from __future__ import annotations

from pydantic import BaseModel, EmailStr


# ==================== Auth ====================


class RegisterRequest(BaseModel):
    email: EmailStr
    password: str
    name: str
    role: str  # patient / doctor / admin
    phone: str | None = None
    gender: str | None = None


class LoginRequest(BaseModel):
    email: EmailStr
    password: str


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user_id: int
    role: str
    name: str


# ==================== User ====================


class UserOut(BaseModel):
    id: int
    email: str
    name: str
    role: str
    phone: str | None = None
    gender: str | None = None

    model_config = {"from_attributes": True}


class PatientProfileUpdate(BaseModel):
    age: int | None = None
    gender: str | None = None
    allergies: list[str] | None = None
    chronic_conditions: list[str] | None = None
    current_meds: list[str] | None = None


# ==================== Doctor ====================


class DoctorOut(BaseModel):
    id: int
    user_id: int
    department_id: int
    title: str
    specialty: str | None = None
    tags: list | None = None  # JSONB 存 list，如 ["儿科", "慢性病"]
    user: UserOut | None = None

    model_config = {"from_attributes": True}


class DoctorPublic(DoctorOut):
    """患者端可见的医生信息，不含 rating_avg"""

    pass
