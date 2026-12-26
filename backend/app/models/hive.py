from datetime import date, datetime
from sqlalchemy import Date, Float, Integer, DateTime, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base

class Hive(Base):
    __tablename__ = "hives"

    id: Mapped[int] = mapped_column(primary_key=True)
    farm_id: Mapped[int] = mapped_column(ForeignKey("farms.id"), index=True) 
    code: Mapped[str] = mapped_column(String(10), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(80))
    zone: Mapped[str] = mapped_column(String(40), default="A")
    status: Mapped[str] = mapped_column(String(10), default="ok")
    issue: Mapped[str] = mapped_column(String(200), default="")
    breed: Mapped[str] = mapped_column(String(40), default="")
    colony_age_months: Mapped[int | None] = mapped_column(Integer, nullable=True)
    honey_yield: Mapped[float] = mapped_column(Float, default=0.0)
    qr_generated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    queen_year: Mapped[int | None] = mapped_column(Integer, nullable=True)
    queen_source: Mapped[str] = mapped_column(String(40), default="")
    last_check: Mapped[date | None] = mapped_column(Date, nullable= True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())