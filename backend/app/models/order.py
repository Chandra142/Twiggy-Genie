from datetime import datetime
import uuid

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.user import utcnow


class CartItem(Base):
    __tablename__ = "cart_items"
    __table_args__ = (UniqueConstraint("user_id", "dish_id", name="uq_cart_user_dish"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    dish_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("dishes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    restaurant_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("restaurants.id", ondelete="CASCADE"), nullable=False, index=True
    )
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, onupdate=utcnow, nullable=False)


class OrderConfirmation(Base):
    __tablename__ = "order_confirmations"

    confirmation_id: Mapped[str] = mapped_column(String(80), primary_key=True)
    user_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    cart_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    cart_snapshot: Mapped[dict] = mapped_column(JSON, nullable=False)

    subtotal: Mapped[int] = mapped_column(Integer, nullable=False)
    delivery_fee: Mapped[int] = mapped_column(Integer, nullable=False)
    tax: Mapped[int] = mapped_column(Integer, nullable=False)
    total: Mapped[int] = mapped_column(Integer, nullable=False)

    max_budget: Mapped[int | None] = mapped_column(Integer, nullable=True)
    budget_exceeded: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    requires_budget_override: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    requires_high_value_approval: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    high_value_approval_id: Mapped[str | None] = mapped_column(String(80), unique=True, nullable=True)
    high_value_approved_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    expires_at: Mapped[datetime] = mapped_column(DateTime, nullable=False, index=True)
    used_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    invalidated_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)


class Order(Base):
    __tablename__ = "orders"
    __table_args__ = (UniqueConstraint("user_id", "idempotency_key", name="uq_order_user_idempotency"),)

    id: Mapped[str] = mapped_column(String(32), primary_key=True, default=lambda: f"ORD-{uuid.uuid4().hex[:8].upper()}")
    user_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    confirmation_id: Mapped[str] = mapped_column(
        String(80), ForeignKey("order_confirmations.confirmation_id"), unique=True, nullable=False
    )
    idempotency_key: Mapped[str | None] = mapped_column(String(120), nullable=True)

    # Persisted status; active lifecycle stage is computed from timestamps on read so it survives restarts.
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="PLACED", index=True)

    subtotal: Mapped[int] = mapped_column(Integer, nullable=False)
    delivery_fee: Mapped[int] = mapped_column(Integer, nullable=False)
    tax: Mapped[int] = mapped_column(Integer, nullable=False)
    total: Mapped[int] = mapped_column(Integer, nullable=False)

    delivery_address: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    delivery_city: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    delivery_lat: Mapped[float | None] = mapped_column(Float, nullable=True)
    delivery_lng: Mapped[float | None] = mapped_column(Float, nullable=True)
    eta_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=30)
    restaurant_summary: Mapped[list[dict]] = mapped_column(JSON, nullable=False, default=list)

    # Order lifecycle timestamps for restart-safe simulation
    placed_at: Mapped[datetime] = mapped_column(DateTime, default=utcnow, nullable=False)
    accepted_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    preparing_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    out_for_delivery_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    delivered_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    cancelled_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    cancellation_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)

    items: Mapped[list["OrderItem"]] = relationship("OrderItem", back_populates="order", cascade="all, delete-orphan")


class OrderItem(Base):
    __tablename__ = "order_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    order_id: Mapped[str] = mapped_column(
        String(32), ForeignKey("orders.id", ondelete="CASCADE"), nullable=False, index=True
    )
    dish_id: Mapped[str] = mapped_column(String(32), nullable=False)
    dish_name: Mapped[str] = mapped_column(String(180), nullable=False)
    restaurant_id: Mapped[str] = mapped_column(String(32), nullable=False)
    restaurant_name: Mapped[str] = mapped_column(String(160), nullable=False)
    quantity: Mapped[int] = mapped_column(Integer, nullable=False)
    unit_price: Mapped[int] = mapped_column(Integer, nullable=False)
    line_total: Mapped[int] = mapped_column(Integer, nullable=False)
    veg_type: Mapped[str] = mapped_column(String(16), nullable=False)
    jain_friendly: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    allergens_snapshot: Mapped[list[str] | None] = mapped_column(JSON, nullable=True, default=list)
    prep_minutes: Mapped[int] = mapped_column(Integer, nullable=False, default=15)

    order: Mapped["Order"] = relationship("Order", back_populates="items")
