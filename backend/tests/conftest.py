import os
from pathlib import Path
import sys
import tempfile

# Point tests at an isolated temporary SQLite database BEFORE importing app modules.
_TMP_DB = Path(tempfile.gettempdir()) / "twiggy_genie_test.db"
if _TMP_DB.exists():
    try:
        _TMP_DB.unlink()
    except OSError:
        pass

os.environ["DATABASE_URL"] = f"sqlite:///{_TMP_DB.as_posix()}"
os.environ["JWT_SECRET"] = "test-secret-key-for-pytest-only-32-chars-minimum"
os.environ["ORDER_STAGE_TIME_SCALE"] = "1.0"
os.environ["CONFIRMATION_TTL_SECONDS"] = "600"
os.environ["SEED_ON_STARTUP"] = "false"

BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import pytest
from fastapi.testclient import TestClient

from app.database import SessionLocal, init_db
from app.main import app

SCRIPTS_DIR = BACKEND_DIR / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))
from seed import seed_database  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def seeded_test_db():
    init_db()
    with SessionLocal() as db:
        summary = seed_database(db, include_demo_user=True)
        assert summary["restaurants_total"] == 120
        assert summary["dishes_total"] == 3000
    yield
    from app.database import engine
    engine.dispose()
    if _TMP_DB.exists():
        try:
            _TMP_DB.unlink()
        except OSError:
            pass


@pytest.fixture(scope="session")
def client(seeded_test_db):
    with TestClient(app) as c:
        yield c


@pytest.fixture()
def db_session():
    with SessionLocal() as db:
        yield db
