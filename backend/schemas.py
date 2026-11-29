from pydantic import BaseModel, EmailStr, ConfigDict, Field, field_validator
from datetime import datetime
from typing import Any, Optional
from urllib.parse import urlparse

class UserBase(BaseModel):
    username: str
    email: EmailStr

class UserCreate(UserBase):
    password: str
    admin_secret: Optional[str] = None

class UserResponse(UserBase):
    id: int
    is_admin: bool
    balance: int
    login_count: int
    request_count: int
    spectral_count: int
    deep_research_count: int
    replenishment_total: int
    created_at: datetime

    class Config:
        from_attributes = True

class Token(BaseModel):
    access_token: str
    token_type: str
    is_admin: bool

class TokenData(BaseModel):
    username: Optional[str] = None

class TempKnowledge(BaseModel):
    content: str


class SaveResultIn(BaseModel):
    model_config = ConfigDict(extra="allow")

    artistName: str = Field(..., min_length=1, max_length=200)
    expertVerdict: str = Field(..., max_length=50_000)
    techniques: list[dict[str, Any]] = Field(default_factory=list)
    vocalRange: dict[str, Any]
    groundingSources: list[dict[str, Any]] = Field(default_factory=list)
    timbre: dict[str, Any] = Field(default_factory=dict)
    tempo: Optional[float] = None
    key: Optional[str] = None
    isDeepResearchEnabled: bool = False
    isSpectralEnabled: bool = False

    @field_validator("groundingSources")
    @classmethod
    def only_http(cls, value: list[dict[str, Any]]) -> list[dict[str, Any]]:
        for source in value:
            uri = str(source.get("uri", "")) if isinstance(source, dict) else ""
            if urlparse(uri).scheme not in ("http", "https"):
                raise ValueError("unsafe grounding URI")
        return value
