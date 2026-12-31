from fastapi.testclient import TestClient


def test_service_metrics_percentiles_and_error_rate(client: TestClient) -> None:
    durations = [10.0, 20.0, 30.0, 40.0, 100.0]
    spans = [
        {
            "span_id": f"test-m-span-{i}",
            "trace_id": f"test-m-trace-{i}",
            "service_name": "test-orders",
            "operation_name": "GET /orders",
            "duration_ms": d,
            "status": "ERROR" if i == 4 else "OK",
        }
        for i, d in enumerate(durations)
    ]
    assert client.post("/api/v1/spans", json=spans).status_code == 201

    res = client.get("/api/v1/metrics/services")
    assert res.status_code == 200
    rows = {r["service_name"]: r for r in res.json()}
    assert "test-orders" in rows

    m = rows["test-orders"]
    assert m["request_count"] == 5
    assert m["error_count"] == 1
    assert m["error_rate_pct"] == 20.0
    assert m["p50_ms"] == 30.0
    assert m["p95_ms"] >= 88.0
    assert m["p99_ms"] >= 97.0
