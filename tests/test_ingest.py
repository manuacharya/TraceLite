from fastapi.testclient import TestClient


def test_health_endpoint(client: TestClient) -> None:
    res = client.get("/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["database"] == "connected"
    assert body["version"] == "0.6.0"


def test_ingest_single_span(client: TestClient) -> None:
    payload = {
        "span_id": "test-span-1",
        "trace_id": "test-trace-1",
        "service_name": "test-gateway",
        "operation_name": "GET /orders",
        "duration_ms": 42.5,
        "status": "OK",
        "attributes": {"http.status_code": 200},
    }
    res = client.post("/api/v1/spans", json=payload)
    assert res.status_code == 201
    assert res.json() == {"status": "accepted", "ingested": 1}


def test_ingest_batch_spans_and_idempotency(client: TestClient) -> None:
    payload = [
        {
            "span_id": "test-span-2",
            "trace_id": "test-trace-2",
            "service_name": "test-gateway",
            "operation_name": "POST /checkout",
            "duration_ms": 120.0,
            "status": "OK",
        },
        {
            "span_id": "test-span-3",
            "trace_id": "test-trace-2",
            "parent_span_id": "test-span-2",
            "service_name": "test-payment",
            "operation_name": "charge_card",
            "duration_ms": 85.3,
            "status": "ERROR",
            "attributes": {"error.type": "CardDeclined"},
        },
    ]
    res1 = client.post("/api/v1/spans", json=payload)
    res2 = client.post("/api/v1/spans", json=payload)
    assert res1.status_code == 201
    assert res1.json()["ingested"] == 2
    assert res2.status_code == 201


def test_ingest_span_validation_error(client: TestClient) -> None:
    bad_payload = {
        "span_id": "test-span-bad",
        "trace_id": "test-trace-bad",
        "service_name": "test-gateway",
        "operation_name": "GET /fail",
        "duration_ms": -5.0,
        "status": "INVALID_STATUS",
    }
    res = client.post("/api/v1/spans", json=bad_payload)
    assert res.status_code == 422


def test_ingest_single_and_batch_logs(client: TestClient) -> None:
    single = {
        "service_name": "test-gateway",
        "level": "INFO",
        "message": "Request received",
        "trace_id": "test-trace-1",
        "span_id": "test-span-1",
        "attributes": {"user_id": "u-123"},
    }
    res_single = client.post("/api/v1/logs", json=single)
    assert res_single.status_code == 201
    assert res_single.json() == {"status": "accepted", "ingested": 1}

    batch = [
        {
            "service_name": "test-payment",
            "level": "ERROR",
            "message": "Payment gateway timeout",
            "trace_id": "test-trace-2",
            "span_id": "test-span-3",
        },
        {
            "service_name": "test-gateway",
            "level": "WARN",
            "message": "Retrying payment call",
            "trace_id": "test-trace-2",
        },
    ]
    res_batch = client.post("/api/v1/logs", json=batch)
    assert res_batch.status_code == 201
    assert res_batch.json() == {"status": "accepted", "ingested": 2}


def test_ingest_empty_batches_rejected(client: TestClient) -> None:
    assert client.post("/api/v1/spans", json=[]).status_code == 422
    assert client.post("/api/v1/logs", json=[]).status_code == 422
