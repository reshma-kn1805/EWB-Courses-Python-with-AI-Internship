"""ORM model storing AI Q&A interactions and grounded record citations."""

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.record import utc_now


class AIInteraction(Base):
    """A saved question/answer exchange with the local Llama model."""

    __tablename__ = "ai_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    question: Mapped[str] = mapped_column(Text, nullable=False)
    answer: Mapped[str] = mapped_column(Text, nullable=False)
    model: Mapped[str] = mapped_column(String(100), nullable=False)
    record_ids_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    matched_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    grounded: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
    )
