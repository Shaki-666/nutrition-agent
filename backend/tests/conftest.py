import os
import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from sqlalchemy.exc import SQLAlchemyError

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.db.session import get_session
from app.main import app
from app.models import Base


@pytest.fixture
def client():
    # PostgreSQL tests use the already migrated Compose database. SQLite keeps local tests runnable without Docker.
    url = os.getenv("TEST_DATABASE_URL")
    if url:
        engine = create_engine(url)
    else:
        engine = create_engine("sqlite+pysqlite:///:memory:", connect_args={"check_same_thread": False}, poolclass=StaticPool)
        Base.metadata.create_all(engine)
    try:
        connection = engine.connect()
    except SQLAlchemyError:
        engine.dispose()
        # Driver tracebacks may expose connection kwargs. A failed connection
        # must remain a failed gate, without printing private credentials.
        pytest.fail("Test database connection unavailable; private connection details withheld", pytrace=False)
    transaction = connection.begin()
    session = Session(bind=connection, join_transaction_mode="create_savepoint")

    def override():
        yield session

    app.dependency_overrides[get_session] = override
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    session.close()
    transaction.rollback()
    connection.close()
    engine.dispose()
