import sys
from pathlib import Path
import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.data.seed_historical import seed_database_if_empty  # noqa: E402
from app.db.database import SessionLocal, init_db  # noqa: E402
from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def db_session():
    init_db()
    db = SessionLocal()
    seed_database_if_empty(db)
    yield db
    db.close()


@pytest.fixture(scope="session")
def client():
    with TestClient(app) as c:
        yield c
