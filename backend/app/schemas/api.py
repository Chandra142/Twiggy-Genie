from pydantic import BaseModel, EmailStr, Field


class RegisterRequest(BaseModel):
    email: EmailStr
    name: str = Field(..., min_length=2, max_length=120)
    password: str = Field(..., min_length=6, max_length=128)
    diet: str = "veg"
    allergens: list[str] = Field(default_factory=list)
    city: str = "Bengaluru"
    address: str = ""
    lat: float | None = None
    lng: float | None = None
    default_budget: int | None = Field(default=None, ge=0, le=100000)


class LoginRequest(BaseModel):
    # Accept seeded .local demo emails (email-validator rejects RFC reserved .local TLDs).
    email: str = Field(..., min_length=3, max_length=255, pattern=r"^[^@\s]+@[^@\s]+\.[^@\s]+$")
    password: str = Field(..., min_length=1, max_length=128)


class ProfileUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    diet: str | None = None
    allergens: list[str] | None = None
    city: str | None = None
    address: str | None = Field(default=None, max_length=255)
    lat: float | None = None
    lng: float | None = None
    default_budget: int | None = Field(default=None, ge=0, le=100000)


class EvalTokenRequest(BaseModel):
    diet: str = Field(..., description="veg, jain, eggetarian, or nonveg")
    allergens: list[str] = Field(default_factory=list)
    city: str = Field(default="Bengaluru", min_length=2, max_length=64)
    budget: int | None = Field(default=None, ge=0, le=100000)
    address: str | None = Field(default=None, max_length=255)


class EvalTokenResponse(BaseModel):
    token: str


class CartMutateRequest(BaseModel):
    dish_id: str = Field(..., min_length=1, max_length=32)
    quantity: int = Field(default=1, ge=0, le=50)
    action: str = Field(default="add", pattern="^(add|set|remove|replace)$")
    replace_dish_id: str | None = Field(default=None, max_length=32)
    max_budget: int | None = Field(default=None, ge=0, le=100000)


class PreviewOrderRequest(BaseModel):
    max_budget: int | None = Field(default=None, ge=0, le=100000)


class HighValueConfirmRequest(BaseModel):
    confirmation_id: str = Field(..., min_length=5, max_length=120)
    acknowledged_total: int = Field(..., ge=1)


class PlaceOrderRequest(BaseModel):
    confirmation_id: str = Field(..., min_length=5, max_length=120)
    high_value_approval_id: str | None = Field(default=None, max_length=120)
    confirm_budget_override: bool = False
    idempotency_key: str | None = Field(default=None, max_length=120)


class CancelOrderRequest(BaseModel):
    reason: str = Field(default="Cancelled by user", max_length=255)


class ChatMessageRequest(BaseModel):
    conversation_id: str | None = None
    message: str = Field(..., min_length=1, max_length=2000)
