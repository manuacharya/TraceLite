from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient

from app.db import pool
from app.main import app


@pytest.fixture(scope="session")
def client() -> Iterator[TestClient]:
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture(autouse=True)
def clean_test_data(client: TestClient) -> Iterator[None]:
    _ = client
    with pool.connection() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM spans WHERE trace_id LIKE 'test-%';")
            cur.execute("DELETE FROM logs WHERE service_name LIKE 'test-%';")
        conn.commit()
    yield
    with pool.connection() as conn:
        with conn.cursor() as cur:
            cur.execute("DELETE FROM spans WHERE trace_id LIKE 'test-%';")
            cur.execute("DELETE FROM logs WHERE service_name LIKE 'test-%';")
        conn.commit()
