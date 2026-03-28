from pydantic import BaseModel
from typing import List, Optional

class DedupeResult(BaseModel):
    group_id: int
    images: List[str]
    type: str
    confidence: float

class FraudAlert(BaseModel):
    invoice_number: Optional[str]
    status: str
    reason: Optional[str]
