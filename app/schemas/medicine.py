from pydantic import BaseModel


class MedicineOut(BaseModel):
    id: int
    name: str
    category: str
    common_dosage: str
    common_frequency: str
    description: str | None = None

    model_config = {"from_attributes": True}
