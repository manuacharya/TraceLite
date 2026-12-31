from datetime import datetime, timedelta, timezone

from fastapi.testclient import TestClient


def test_trace_correlation_and_filtering(client: TestClient) -> None:
    base = datetime.now(timezone.utc) - timedelta(seconds=10)

    spans = [
        {
            "span_id": "test-q-root",
            "trace_id": "test-q-trace-1",
            "service_name": "test-gateway",
            "operation_name": "POST /checkout",
            "start_time": base.isoformat(),
            "duration_ms": 200.0,
            "status": "OK",
        },
        {
            "span_id": "test-q-child",
            "trace_id": "test-q-trace-1",
            "parent_span_id": "test-q-root",
            "service_name": "test-payment",
            "operation_name": "charge_card",
            "start_time": (base + timedelta(milliseconds=40)).isoformat(),
            "duration_ms": 120.0,
            "status": "ERROR",
        },
    ]
    logs = [
        {
            "timestamp": (base + timedelta(milliseconds=10)).isoformat(),
            "service_name": "test-gateway",
            "level": "INFO",
            "message": "Checkout started for cart-42",
            "trace_id": "test-q-trace-1",
            "span_id": "test-q-root",
        },
        {
            "timestamp": (base + timedelta(milliseconds=90)).isoformat(),
            "service_name": "test-payment",
            "level": "ERROR",
            "message": "Upstream bank timeout",
            "trace_id": "test-q-trace-1",
            "span_id": "test-q-child",
        },
    ]

    assert client.post("/api/v1/spans", json=spans).status_code == 201
    assert client.post("/api/v1/logs", json=logs).status_code == 201

    # Filter traces by downstream service + ERROR status
    res = client.get("/api/v1/traces", params={"service": "test-payment", "status": "ERROR"})
    assert res.status_code == 200
    traces = res.json()
    assert len(traces) == 1
    assert traces[0]["trace_id"] == "test-q-trace-1"
    assert traces[0]["root_service"] == "test-gateway"
    assert traces[0]["span_count"] == 2
    assert traces[0]["error_count"] == 1
    assert traces[0]["status"] == "ERROR"

    # Trace detail returns both spans and correlated logs
    detail = client.get("/api/v1/traces/test-q-trace-1")
    assert detail.status_code == 200
    body = detail.json()
    assert len(body["spans"]) == 2
    assert len(body["logs"]) == 2
    assert body["total_duration_ms"] >= 200.0

    # Log search by query text
    log_res = client.get("/api/v1/logs", params={"q": "bank timeout", "level": "ERROR"})
    assert log_res.status_code == 200
    matched = log_res.json()
    assert len(matched) == 1
    assert matched[0]["trace_id"] == "test-q-trace-1"


def test_trace_not_found(client: TestClient) -> None:
    res = client.get("/api/v1/traces/test-does-not-exist")
    assert res.status_code == 404
