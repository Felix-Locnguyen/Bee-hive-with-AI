from datetime import datetime, date
from pydantic import BaseModel, Field

STATUS_PATTERN = "^(ok|watch|bad)$"

class HiveCreate(BaseModel):
    farm_id: int = 1
    code: str | None = Field(default=None, min_length=1, max_length=10)
    name: str | None = Field(default=None, min_length=2, max_length=80)
    zone: str = Field(default="A", min_length=1, max_length=40)
    status: str = Field(default="ok", pattern=STATUS_PATTERN)
    issue: str = Field(default="", max_length=200)
    breed: str = Field(default="", max_length=40)
    colony_age_months: int | None = Field(default=None, ge=0, le=240)
    honey_yield: float = Field(default=0.0, ge=0)
    qr_generated_at: datetime | None = None
    queen_year: int | None = Field(default=None, ge=2000, le=2100)
    queen_source: str = Field(default="", max_length=40)
    last_check: date | None = None


class HiveUpdate(BaseModel):
    farm_id: int | None = None
    code: str | None = Field(default=None, min_length=1, max_length=10)
    name: str | None = Field(default=None, min_length=2, max_length=80)
    zone: str | None = Field(default=None, min_length=1, max_length=40)
    status: str | None = Field(default=None, pattern=STATUS_PATTERN)
    issue: str | None = Field(default=None, max_length=200)
    breed: str | None = Field(default=None, max_length=40)
    colony_age_months: int | None = Field(default=None, ge=0, le=240)
    honey_yield: float | None = Field(default=None, ge=0)
    qr_generated_at: datetime | None = None
    queen_year: int | None = Field(default=None, ge=2000, le=2100)
    queen_source: str | None = Field(default=None, max_length=40)
    last_check: date | None = None


class HiveRead(BaseModel):
    id: int
    farm_id: int
    code: str
    name: str
    zone: str
    status: str
    issue: str
    breed: str = ""
    colony_age_months: int | None = None
    honey_yield: float = 0.0
    qr_generated_at: datetime | None = None
    queen_year: int | None
    queen_source: str
    last_check: date | None
    created_at: datetime

    model_config = {"from_attributes": True}