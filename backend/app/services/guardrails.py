from app.config import settings
from app.models import Dish, Restaurant, User
from app.utils.constants import (
    ALLERGEN_DISCLAIMER,
    normalize_allergens,
    normalize_diet,
)


class GuardrailError(Exception):
    """Structured error raised whenever a safety, policy, or state invariant fails."""

    def __init__(self, code: str, message: str, status_code: int = 400, details: dict | None = None):
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.details = details or {}

    def to_dict(self) -> dict:
        return {
            "error": self.code,
            "message": self.message,
            "details": self.details,
            "allergen_disclaimer": ALLERGEN_DISCLAIMER,
        }


def check_diet_compatibility(dish: Dish, diet: str) -> tuple[bool, str | None]:
    """Enforce the user's configured dietary classification against structured dish metadata."""
    try:
        canonical_diet = normalize_diet(diet)
    except ValueError as exc:
        return False, str(exc)

    veg_type = (dish.veg_type or "").strip().lower()
    dish_allergens = set(normalize_allergens(dish.allergens or []))

    if canonical_diet == "veg":
        if veg_type != "veg":
            return False, f"'{dish.name}' is classified as '{veg_type}', which violates your vegetarian diet."
        if "egg" in dish_allergens:
            return False, f"'{dish.name}' lists 'egg' as an allergen, which violates your vegetarian diet."
        if "shellfish" in dish_allergens:
            return False, f"'{dish.name}' lists 'shellfish' as an allergen, which violates your vegetarian diet."
        return True, None

    if canonical_diet == "jain":
        if veg_type != "veg" or not dish.jain_friendly:
            return False, f"'{dish.name}' is not verified Jain-friendly."
        if "egg" in dish_allergens or "shellfish" in dish_allergens:
            return False, f"'{dish.name}' contains non-Jain allergens ({', '.join(sorted(dish_allergens))})."
        return True, None

    if canonical_diet == "eggetarian":
        if veg_type not in ("veg", "egg"):
            return False, f"'{dish.name}' is classified as '{veg_type}', which violates your eggetarian diet."
        if "shellfish" in dish_allergens:
            return False, f"'{dish.name}' lists 'shellfish' as an allergen, which violates your eggetarian diet."
        return True, None

    # nonveg allows all veg_type values; allergen checks still apply separately.
    return True, None


def check_allergen_safety(dish: Dish, user_allergens: list[str]) -> tuple[bool, str | None, list[str]]:
    """
    Compare normalized dish allergens against the user's allergen profile.
    Missing (None) allergen metadata fails closed whenever the user has any allergen restriction.
    """
    blocked = set(normalize_allergens(user_allergens))
    if not blocked:
        return True, None, []

    if dish.allergens is None:
        return (
            False,
            f"'{dish.name}' has missing allergen metadata and cannot be safely ordered with your allergen profile ({', '.join(sorted(blocked))}).",
            sorted(blocked),
        )

    dish_set = set(normalize_allergens(dish.allergens))
    conflicts = sorted(blocked.intersection(dish_set))
    if conflicts:
        return (
            False,
            f"'{dish.name}' contains restricted allergen(s): {', '.join(conflicts)}.",
            conflicts,
        )
    return True, None, []


def validate_quantity(quantity: int) -> None:
    if not isinstance(quantity, int) or isinstance(quantity, bool):
        raise GuardrailError("INVALID_QUANTITY", "Quantity must be an integer.", status_code=400)
    if quantity < 1:
        raise GuardrailError("INVALID_QUANTITY", "Quantity must be at least 1.", status_code=400)
    if quantity > 50:
        raise GuardrailError("INVALID_QUANTITY", "Quantity cannot exceed 50 per item in a single order.", status_code=400)


def evaluate_dish_eligibility(
    dish: Dish,
    restaurant: Restaurant | None,
    user: User,
    extra_allergens: list[str] | None = None,
    strict_jain: bool = False,
) -> tuple[bool, list[str]]:
    """Return (is_eligible, reasons_list) for displaying or enforcing dish safety."""
    reasons: list[str] = []
    if restaurant is None:
        reasons.append("Restaurant not found.")
        return False, reasons
    if not restaurant.is_open:
        reasons.append(f"{restaurant.name} is currently closed and not accepting orders.")

    diet_to_check = "jain" if strict_jain else user.diet
    diet_ok, diet_msg = check_diet_compatibility(dish, diet_to_check)
    if not diet_ok and diet_msg:
        reasons.append(diet_msg)

    combined_allergens = normalize_allergens(list(user.allergens or []) + list(extra_allergens or []))
    allergen_ok, allergen_msg, _conflicts = check_allergen_safety(dish, combined_allergens)
    if not allergen_ok and allergen_msg:
        reasons.append(allergen_msg)

    return len(reasons) == 0, reasons


def validate_dish_for_user(
    dish: Dish | None,
    restaurant: Restaurant | None,
    user: User,
    quantity: int = 1,
    check_open: bool = True,
) -> None:
    """Centralized write-time guardrail shared by REST APIs, MCP tools, and order placement."""
    validate_quantity(quantity)

    if dish is None:
        raise GuardrailError("DISH_NOT_FOUND", "The requested dish does not exist.", status_code=404)
    if restaurant is None:
        raise GuardrailError("RESTAURANT_NOT_FOUND", "The restaurant for this dish does not exist.", status_code=404)
    if dish.price < 0:
        raise GuardrailError("INVALID_PRICE", "Dish price cannot be negative.", status_code=400)

    if check_open and not restaurant.is_open:
        raise GuardrailError(
            "RESTAURANT_CLOSED",
            f"'{restaurant.name}' ({restaurant.id}) is currently closed and cannot accept orders.",
            status_code=409,
            details={"restaurant_id": restaurant.id, "restaurant_name": restaurant.name, "open_hours": restaurant.open_hours},
        )

    diet_ok, diet_msg = check_diet_compatibility(dish, user.diet)
    if not diet_ok:
        raise GuardrailError(
            "DIET_VIOLATION",
            diet_msg or "Dish violates your dietary preferences.",
            status_code=409,
            details={
                "dish_id": dish.id,
                "dish_name": dish.name,
                "dish_veg_type": dish.veg_type,
                "dish_jain_friendly": dish.jain_friendly,
                "user_diet": user.diet,
            },
        )

    allergen_ok, allergen_msg, conflicts = check_allergen_safety(dish, user.allergens or [])
    if not allergen_ok:
        code = "MISSING_ALLERGEN_METADATA" if dish.allergens is None else "ALLERGEN_VIOLATION"
        raise GuardrailError(
            code,
            allergen_msg or "Dish violates your allergen restrictions.",
            status_code=409,
            details={
                "dish_id": dish.id,
                "dish_name": dish.name,
                "conflicting_allergens": conflicts,
                "dish_allergens": dish.allergens,
                "user_allergens": user.allergens or [],
            },
        )


def calculate_charges(subtotal: int) -> dict:
    """Server-side authoritative price calculation."""
    if subtotal < 0:
        raise GuardrailError("INVALID_TOTAL", "Order subtotal cannot be negative.", status_code=400)
    if subtotal == 0:
        return {"subtotal": 0, "delivery_fee": 0, "tax": 0, "total": 0}

    delivery_fee = 0 if subtotal >= settings.free_delivery_threshold_inr else settings.delivery_fee_inr
    tax = int(round(subtotal * (settings.gst_rate_percent / 100.0)))
    total = subtotal + delivery_fee + tax
    return {
        "subtotal": subtotal,
        "delivery_fee": delivery_fee,
        "tax": tax,
        "total": total,
    }
