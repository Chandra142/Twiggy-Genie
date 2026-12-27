import math
import re

ALLERGEN_DISCLAIMER = (
    "Allergen info comes from the restaurant dataset and cannot guarantee "
    "the absence of cross-contamination in the kitchen."
)

VALID_DIETS = ("veg", "jain", "eggetarian", "nonveg")

DIET_ALIASES: dict[str, str] = {
    "veg": "veg",
    "vegetarian": "veg",
    "pure veg": "veg",
    "pure_veg": "veg",
    "veggie": "veg",
    "jain": "jain",
    "jain_friendly": "jain",
    "jain-friendly": "jain",
    "eggetarian": "eggetarian",
    "egg": "eggetarian",
    "eggitarian": "eggetarian",
    "ovo-vegetarian": "eggetarian",
    "nonveg": "nonveg",
    "non-veg": "nonveg",
    "non_veg": "nonveg",
    "non vegetarian": "nonveg",
    "non-vegetarian": "nonveg",
}

# Maps user/dataset allergen strings and common aliases to canonical dataset allergen keys.
# "nut" / "nuts" conservatively expand to both peanut and tree_nut.
ALLERGEN_ALIASES: dict[str, tuple[str, ...]] = {
    "peanut": ("peanut",),
    "peanuts": ("peanut",),
    "groundnut": ("peanut",),
    "groundnuts": ("peanut",),
    "mungfali": ("peanut",),
    "moongfali": ("peanut",),
    "peanut_oil": ("peanut",),
    "peanut_butter": ("peanut",),
    "tree_nut": ("tree_nut",),
    "tree_nuts": ("tree_nut",),
    "treenut": ("tree_nut",),
    "treenuts": ("tree_nut",),
    "almond": ("tree_nut",),
    "almonds": ("tree_nut",),
    "badam": ("tree_nut",),
    "cashew": ("tree_nut",),
    "cashews": ("tree_nut",),
    "kaju": ("tree_nut",),
    "walnut": ("tree_nut",),
    "walnuts": ("tree_nut",),
    "pistachio": ("tree_nut",),
    "pistachios": ("tree_nut",),
    "pista": ("tree_nut",),
    "hazelnut": ("tree_nut",),
    "hazelnuts": ("tree_nut",),
    "pecan": ("tree_nut",),
    "macadamia": ("tree_nut",),
    "nut": ("peanut", "tree_nut"),
    "nuts": ("peanut", "tree_nut"),
    "dairy": ("dairy",),
    "milk": ("dairy",),
    "lactose": ("dairy",),
    "cheese": ("dairy",),
    "paneer": ("dairy",),
    "butter": ("dairy",),
    "ghee": ("dairy",),
    "cream": ("dairy",),
    "curd": ("dairy",),
    "yogurt": ("dairy",),
    "yoghurt": ("dairy",),
    "dahi": ("dairy",),
    "malai": ("dairy",),
    "whey": ("dairy",),
    "gluten": ("gluten",),
    "wheat": ("gluten",),
    "maida": ("gluten",),
    "atta": ("gluten",),
    "barley": ("gluten",),
    "rye": ("gluten",),
    "soy": ("soy",),
    "soya": ("soy",),
    "soybean": ("soy",),
    "soybeans": ("soy",),
    "soy_sauce": ("soy",),
    "tofu": ("soy",),
    "egg": ("egg",),
    "eggs": ("egg",),
    "anda": ("egg",),
    "egg_white": ("egg",),
    "egg_yolk": ("egg",),
    "shellfish": ("shellfish",),
    "prawn": ("shellfish",),
    "prawns": ("shellfish",),
    "shrimp": ("shellfish",),
    "shrimps": ("shellfish",),
    "crab": ("shellfish",),
    "lobster": ("shellfish",),
    "mussel": ("shellfish",),
    "mussels": ("shellfish",),
    "oyster": ("shellfish",),
    "squid": ("shellfish",),
    "crustacean": ("shellfish",),
    "crustaceans": ("shellfish",),
}

# Centroid coordinates derived from the 20 dataset restaurants in each city.
CITY_CENTERS: dict[str, tuple[float, float]] = {
    "Bengaluru": (12.9680, 77.5871),
    "Chennai": (13.0689, 80.2747),
    "Delhi": (28.6225, 77.2146),
    "Hyderabad": (17.3892, 78.4804),
    "Mumbai": (19.0590, 72.8782),
    "Pune": (18.5116, 73.8745),
}

SUPPORTED_CITIES = tuple(CITY_CENTERS.keys())


def normalize_city(city: str | None) -> str:
    if not city:
        return ""
    cleaned = city.strip()
    lower = cleaned.lower()
    aliases = {"bangalore": "Bengaluru", "bombay": "Mumbai", "madras": "Chennai", "new delhi": "Delhi"}
    if lower in aliases:
        return aliases[lower]
    for canonical in SUPPORTED_CITIES:
        if canonical.lower() == lower:
            return canonical
    return cleaned


def normalize_diet(diet: str | None) -> str:
    if not diet:
        raise ValueError(f"Diet is required. Supported values: {', '.join(VALID_DIETS)}")
    key = re.sub(r"\s+", " ", diet.strip().lower())
    if key in DIET_ALIASES:
        return DIET_ALIASES[key]
    raise ValueError(f"Unsupported diet '{diet}'. Supported values: {', '.join(VALID_DIETS)}")


def normalize_allergens(allergens: list[str] | str | None) -> list[str]:
    """Normalize allergen inputs into a sorted deduplicated list of canonical keys."""
    if not allergens:
        return []
    raw_items = [allergens] if isinstance(allergens, str) else list(allergens)
    normalized: set[str] = set()
    for item in raw_items:
        if not item:
            continue
        for token in re.split(r"[,;]+", str(item)):
            cleaned = re.sub(r"[\s\-]+", "_", token.strip().lower()).strip("_")
            if not cleaned or cleaned in ("none", "nil", "na", "n/a"):
                continue
            if cleaned in ALLERGEN_ALIASES:
                normalized.update(ALLERGEN_ALIASES[cleaned])
            else:
                # Preserve unknown allergen tokens strictly so guardrails never silently drop them.
                normalized.add(cleaned)
    return sorted(normalized)


def get_city_center(city: str | None) -> tuple[float, float] | None:
    canon = normalize_city(city)
    return CITY_CENTERS.get(canon)


def haversine_km(lat1: float, lng1: float, lat2: float, lng2: float) -> float:
    """Great-circle distance in km between two latitude/longitude points."""
    earth_radius_km = 6371.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = math.radians(lat2 - lat1)
    dl = math.radians(lng2 - lng1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2.0 * earth_radius_km * math.asin(math.sqrt(a))


def estimate_delivery(
    restaurant_lat: float,
    restaurant_lng: float,
    prep_minutes: int,
    user_lat: float | None = None,
    user_lng: float | None = None,
    user_city: str | None = None,
    restaurant_city: str | None = None,
) -> dict:
    """
    Estimate distance (km), travel time (min), and total ETA (min).
    Model: estimated rider speed ~25 km/h (2.4 min/km) + 3 min pickup/handoff.
    Note: This is a deterministic estimate, NOT real-world live traffic data.
    """
    distance_source = "user_coordinates"
    target_lat, target_lng = user_lat, user_lng
    if target_lat is None or target_lng is None:
        city_hint = user_city or restaurant_city
        center = get_city_center(city_hint)
        if center is not None:
            target_lat, target_lng = center
            distance_source = "city_center_estimate"
        else:
            # Fallback when no city or coordinates are available.
            return {
                "distance_km": None,
                "travel_minutes": 15,
                "prep_minutes": prep_minutes,
                "eta_minutes": prep_minutes + 15,
                "eta_is_estimate": True,
                "eta_basis": "fallback_default_travel_estimate",
            }

    dist_km = round(haversine_km(restaurant_lat, restaurant_lng, target_lat, target_lng), 2)
    travel_minutes = max(5, math.ceil(dist_km * 2.4) + 3)
    return {
        "distance_km": dist_km,
        "travel_minutes": travel_minutes,
        "prep_minutes": prep_minutes,
        "eta_minutes": prep_minutes + travel_minutes,
        "eta_is_estimate": True,
        "eta_basis": f"{distance_source} (~25 km/h + 3 min pickup)",
    }
