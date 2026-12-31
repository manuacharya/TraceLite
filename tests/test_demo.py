from fastapi.testclient import TestClient

from app.db import pool


def test_demo_generate_endpoint_and_correlation(client: TestClient) -> None:
    with pool.connection() as conn:
        with conn.cursor() as cur:
            cur.execute("SELECT COALESCE(MAX(id), 0) AS max_id FROM logs;")
            max_log_id = int(cur.fetchone()["max_id"])

    trace_ids: list[str] = []
    try:
        res = client.post(
            "/api/v1/demo/generate",
            json={
                "traces": 4,
                "window_minutes": 5,
                "error_rate": 0.25,
                "slow_rate": 0.25,
                "seed": 7,
            },
        )
        assert res.status_code == 201
        body = res.json()
        assert body["status"] == "generated"
        assert body["traces_created"] == 4
        assert body["ok_traces"] + body["slow_traces"] + body["error_traces"] == 4
        assert body["ingested_spans"] > 0
        assert body["ingested_logs"] > 0
        trace_ids = body["trace_ids"]
        assert len(trace_ids) == 4

        detail = client.get(f"/api/v1/traces/{trace_ids[0]}")
        assert detail.status_code == 200
        assert len(detail.json()["spans"]) >= 2
    finally:
        with pool.connection() as conn:
            with conn.cursor() as cur:
                if trace_ids:
                    cur.execute("DELETE FROM spans WHERE trace_id = ANY(%s);", (trace_ids,))
                cur.execute("DELETE FROM logs WHERE id > %s;", (max_log_id,))
            conn.commit()


def test_demo_generate_validation_error(client: TestClient) -> None:
    too_many = client.post("/api/v1/demo/generate", json={"traces": 100})
    assert too_many.status_code == 422

    bad_rates = client.post(
        "/api/v1/demo/generate",
        json={"traces": 5, "error_rate": 0.7, "slow_rate": 0.5},
    )
    assert bad_rates.status_code == 422
