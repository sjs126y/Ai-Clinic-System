from __future__ import annotations

from pydantic import BaseModel


class PrescriptionItemIn(BaseModel):
    drug_name: str
    dosage: str
    frequency: str
    duration: str | None = None


class CreatePrescriptionRequest(BaseModel):
    appointment_id: int
    items: list[PrescriptionItemIn]


class PrescriptionItemOut(BaseModel):
    id: int
    drug_name: str
    dosage: str
    frequency: str
    duration: str | None = None

    model_config = {"from_attributes": True}


class PrescriptionOut(BaseModel):
    id: int
    appointment_id: int
    doctor_id: int
    patient_id: int
    review_outcome: str | None = None
    review_score: float | None = None
    review_detail: dict | None = None
    items: list[PrescriptionItemOut] = []

    model_config = {"from_attributes": True}


class AgentScoreOut(BaseModel):
    id: int
    prescription_id: int
    agent_role: str
    hit_rate: float
    miss_rate: float
    target_agent: str | None = None

    model_config = {"from_attributes": True}
