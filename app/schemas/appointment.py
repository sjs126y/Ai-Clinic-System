from __future__ import annotations

import datetime

from pydantic import BaseModel


class DepartmentOut(BaseModel):
    id: int
    name: str
    description: str | None = None

    model_config = {"from_attributes": True}


class ScheduleOut(BaseModel):
    id: int
    doctor_id: int
    date: datetime.date
    period: str
    max_patients: int
    booked_count: int
    available: int  # max_patients - booked_count

    model_config = {"from_attributes": True}


class CreateAppointmentRequest(BaseModel):
    doctor_id: int
    department_id: int
    schedule_id: int
    scheduled_date: datetime.date
    period: str
    patient_id: int | None = None  # AI Agent 可指定患者 ID，普通患者忽略


class AppointmentOut(BaseModel):
    id: int
    patient_id: int
    doctor_id: int | None = None
    department_id: int | None = None
    scheduled_date: datetime.date | None = None
    period: str | None = None
    status: str
    triage_result: dict | None = None
    block_count: int = 0
    created_at: datetime.datetime | None = None
    doctor: "DoctorPublic | None" = None  # noqa: F821
    department: DepartmentOut | None = None

    model_config = {"from_attributes": True}


class AppointmentDetailOut(AppointmentOut):
    patient: "UserOut | None" = None  # noqa: F821
    doctor: "DoctorOut | None" = None  # noqa: F821
    prescription: "PrescriptionOut | None" = None  # noqa: F821
    visit_record: "VisitRecordOut | None" = None  # noqa: F821


# ─── Admin 请求体 ───


class CreateDepartmentRequest(BaseModel):
    name: str
    description: str | None = None


class UpdateDepartmentRequest(BaseModel):
    name: str | None = None
    description: str | None = None


class CreateDoctorRequest(BaseModel):
    email: str
    name: str
    department_id: int
    title: str
    specialty: str | None = None


class UpdateDoctorRequest(BaseModel):
    title: str | None = None
    specialty: str | None = None
    department_id: int | None = None
    tags: str | None = None


class CreateScheduleRequest(BaseModel):
    doctor_id: int
    date: datetime.date
    period: str
    max_patients: int = 20


class AddMedicineRequest(BaseModel):
    name: str
    category: str
    common_dosage: str = ""
    common_frequency: str = ""
    price: int = 0  # 分
    description: str = ""


class UpdateMedicineRequest(BaseModel):
    name: str | None = None
    category: str | None = None
    common_dosage: str | None = None
    common_frequency: str | None = None
    price: int | None = None  # 分
    description: str | None = None


from app.schemas.auth import UserOut, DoctorOut, DoctorPublic  # noqa: E402
from app.schemas.prescription import PrescriptionOut, VisitRecordOut  # noqa: E402

# 显式重建模型，确保前向引用（"DoctorPublic"）正确解析
AppointmentOut.model_rebuild()
AppointmentDetailOut.model_rebuild()
