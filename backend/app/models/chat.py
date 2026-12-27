from datetime import datetime
import uuid

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.user import utcnow


class Conversation(Base):
    __tablename__ = "conversations"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=lambda: f"conv_{uuid.uuid4().hex[:16]}")
    user_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(120), nullable=False, default="New conversation")

    # Explicit confirmation state tracked outside the LLM prompt.
    pending_confirmation_id: Mapped[str | None] = mapped_column(String(80), nullable=True)
    confirmation_stage: Mapped[str] = mapped_column(
        String(32), nullable=False, default="NONE"
    )  # NONE | AWAITING_STANDARD | AWAITING_HIGH_VALUE
    pending_high_value_total: Mapped[int | None] = mapped_column(Integer, nullable=True)
    pending_budget_override: Mapped[bool] = mapped_column(Integer, nullable=False, default=0)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)

    messages: Mapped[list["Message"]] = relationship(
        "Message", back_populates="conversation", cascade="all, delete-orphan", order_by="Message.id"
    )


class Message(Base):
    __tablename__ = "messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    conversation_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    role: Mapped[str] = mapped_column(String(16), nullable=False)  # user | assistant
    content: Mapped[str] = mapped_column(Text, nullable=False, default="")

    # Sanitized UI metadata (never stores chain-of-thought or secrets).
    tool_calls_trace: Mapped[list[dict] | None] = mapped_column(JSON, nullable=True)
    recommended_dishes: Mapped[list[dict] | None] = mapped_column(JSON, nullable=True)
    confirmation_card: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    order_card: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)

    conversation: Mapped["Conversation"] = relationship("Conversation", back_populates="messages")
