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

    model_config = {"from_attributes": True}


class AppointmentDetailOut(AppointmentOut):
    patient: "UserOut | None" = None  # noqa: F821
    doctor: "DoctorOut | None" = None  # noqa: F821
    prescription: "PrescriptionOut | None" = None  # noqa: F821


from app.schemas.auth import UserOut, DoctorOut  # noqa: E402
from app.schemas.prescription import PrescriptionOut  # noqa: E402
