from pydantic import BaseModel, Field
from typing import Optional


class ProviderCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    email: str = Field(min_length=5)
    bio: str = ""
    services: list[str] = []
    certifications: list[str] = []


class ProviderUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=200)
    bio: Optional[str] = None
    services: Optional[list[str]] = None
    certifications: Optional[list[str]] = None
    category: Optional[str] = None


class ProviderResponse(BaseModel):
    id: int
    name: str
    email: str
    bio: str
    services: list[str]
    certifications: list[str]
    category: Optional[str]
    classification_confidence: Optional[float]
    classification_status: str
    created_at: str
    updated_at: str


class ClassificationResult(BaseModel):
    category: str
    confidence: float = Field(ge=0.0, le=1.0)
    reasoning: str


class ClassifyRequest(BaseModel):
    provider_id: Optional[int] = None
    batch: bool = False


class ReviewAction(BaseModel):
    final_category: str
    reviewed_by: str = "admin"
