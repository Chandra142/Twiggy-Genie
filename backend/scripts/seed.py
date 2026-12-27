"""Idempotent database seed script for Twiggy Genie.

Loads the 120 restaurants and 3,000 dishes from data/twiggy_genie_v1/
preserving their original IDs (R001..R120, D0001..D3000), and creates a
demo student account for quick login if it does not already exist.
"""

import json
from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy.orm import Session

from app.config import settings
from app.database import SessionLocal, init_db
from app.models import Dish, Restaurant, User
from app.utils.constants import get_city_center, normalize_allergens
from app.utils.security import hash_password


def seed_database(db: Session, dataset_dir: Path | None = None, include_demo_user: bool = True) -> dict:
    data_path = dataset_dir or settings.resolved_dataset_dir
    restaurants_file = data_path / "restaurants.json"
    dishes_file = data_path / "dishes.json"

    if not restaurants_file.exists() or not dishes_file.exists():
        raise FileNotFoundError(
            f"Dataset files not found in {data_path}. Expected restaurants.json and dishes.json."
        )

    restaurants_raw = json.loads(restaurants_file.read_text(encoding="utf-8"))
    dishes_raw = json.loads(dishes_file.read_text(encoding="utf-8"))

    restaurants_added = 0
    restaurants_updated = 0
    for r in restaurants_raw:
        existing = db.get(Restaurant, r["id"])
        fields = {
            "name": str(r["name"]).strip(),
            "city": str(r["city"]).strip(),
            "cuisine": str(r["cuisine"]).strip(),
            "description": str(r.get("description", "")),
            "lat": float(r["lat"]),
            "lng": float(r["lng"]),
            "rating": float(r["rating"]),
            "open_hours": str(r.get("open_hours", "10:00-23:00")),
            "is_open": bool(r["is_open"]),
            "price_band": int(r["price_band"]),
        }
        if existing is None:
            db.add(Restaurant(id=str(r["id"]), **fields))
            restaurants_added += 1
        else:
            for key, value in fields.items():
                setattr(existing, key, value)
            restaurants_updated += 1

    db.flush()

    dishes_added = 0
    dishes_updated = 0
    for d in dishes_raw:
        existing = db.get(Dish, d["id"])
        raw_allergens = d.get("allergens")
        norm_allergens = None if raw_allergens is None else normalize_allergens(raw_allergens)
        fields = {
            "restaurant_id": str(d["restaurant_id"]),
            "name": str(d["name"]).strip(),
            "veg_type": str(d["veg_type"]).strip().lower(),
            "jain_friendly": bool(d["jain_friendly"]),
            "spice_level": int(d["spice_level"]),
            "allergens": norm_allergens,
            "price": int(d["price"]),
            "prep_minutes": int(d["prep_minutes"]),
            "rating": float(d["rating"]),
        }
        if existing is None:
            db.add(Dish(id=str(d["id"]), **fields))
            dishes_added += 1
        else:
            for key, value in fields.items():
                setattr(existing, key, value)
            dishes_updated += 1

    demo_created = False
    if include_demo_user and settings.demo_user_email:
        demo_email = settings.demo_user_email.strip().lower()
        existing_demo = db.query(User).filter(User.email == demo_email).first()
        if existing_demo is None:
            center = get_city_center("Bengaluru")
            db.add(
                User(
                    email=demo_email,
                    name="Demo Student",
                    password_hash=hash_password(settings.demo_user_password),
                    is_eval=False,
                    diet="veg",
                    allergens=["peanut"],
                    city="Bengaluru",
                    address="MG Road, Bengaluru",
                    lat=center[0] if center else None,
                    lng=center[1] if center else None,
                    default_budget=500,
                )
            )
            demo_created = True

    db.commit()
    return {
        "restaurants_added": restaurants_added,
        "restaurants_updated": restaurants_updated,
        "restaurants_total": db.query(Restaurant).count(),
        "dishes_added": dishes_added,
        "dishes_updated": dishes_updated,
        "dishes_total": db.query(Dish).count(),
        "demo_user_created": demo_created,
    }


def main() -> None:
    init_db()
    with SessionLocal() as db:
        summary = seed_database(db)
    print("Seed completed:", json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
