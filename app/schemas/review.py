from __future__ import annotations

from pydantic import BaseModel


class CreateReviewRequest(BaseModel):
    appointment_id: int
    doctor_id: int
    rating: int  # 1-5
    comment: str | None = None


class ReviewOut(BaseModel):
    id: int
    patient_id: int
    doctor_id: int
    appointment_id: int
    rating: int
    comment: str | None = None

    model_config = {"from_attributes": True}
