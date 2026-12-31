"""Shared stdlib-only traffic generator for TraceLite CLI and API."""

from __future__ import annotations

import random
from datetime import datetime, timedelta, timezone
from typing import Any


def _make_id(rng: random.Random, prefix: str, hex_len: int = 12) -> str:
    return f"{prefix}-{rng.getrandbits(hex_len * 4):0{hex_len}x}"


def _add_ms(dt: datetime, ms: float) -> datetime:
    return dt + timedelta(milliseconds=ms)


def _make_span(
    rng: random.Random,
    *,
    trace_id: str,
    parent_span_id: str | None,
    service: str,
    operation: str,
    start_time: datetime,
    duration_ms: float,
    status: str = "OK",
    attributes: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "span_id": _make_id(rng, "sp", 12),
        "trace_id": trace_id,
        "parent_span_id": parent_span_id,
        "service_name": service,
        "operation_name": operation,
        "start_time": start_time.isoformat(),
        "duration_ms": round(max(duration_ms, 0.1), 2),
        "status": status,
        "attributes": attributes or {},
    }


def _make_log(
    *,
    timestamp: datetime,
    service: str,
    level: str,
    message: str,
    trace_id: str | None = None,
    span_id: str | None = None,
    attributes: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "timestamp": timestamp.isoformat(),
        "service_name": service,
        "level": level,
        "message": message,
        "trace_id": trace_id,
        "span_id": span_id,
        "attributes": attributes or {},
    }


def _build_checkout_trace(
    rng: random.Random,
    trace_start: datetime,
    scenario: str,
) -> tuple[str, list[dict[str, Any]], list[dict[str, Any]]]:
    trace_id = _make_id(rng, "tr", 16)
    user_id = f"usr-{rng.randint(100, 999)}"
    order_id = f"ord-{rng.randint(10000, 99999)}"
    amount_inr = round(rng.uniform(299.0, 6499.0), 2)
    spans: list[dict[str, Any]] = []
    logs: list[dict[str, Any]] = []

    root_id = _make_id(rng, "sp", 12)
    auth_start = _add_ms(trace_start, rng.uniform(2.0, 6.0))
    auth_dur = rng.uniform(9.0, 26.0)
    auth_span = _make_span(
        rng,
        trace_id=trace_id,
        parent_span_id=root_id,
        service="auth-service",
        operation="verify_token",
        start_time=auth_start,
        duration_ms=auth_dur,
        attributes={"auth.scheme": "Bearer", "user.id": user_id},
    )
    spans.append(auth_span)
    logs.append(
        _make_log(
            timestamp=_add_ms(auth_start, auth_dur * 0.5),
            service="auth-service",
            level="DEBUG",
            message=f"Verified JWT for {user_id}",
            trace_id=trace_id,
            span_id=auth_span["span_id"],
            attributes={"user_id": user_id},
        )
    )

    order_start = _add_ms(auth_start, auth_dur + rng.uniform(2.0, 5.0))
    order_id_span = _make_id(rng, "sp", 12)

    db_start = _add_ms(order_start, rng.uniform(3.0, 7.0))
    db_dur = rng.uniform(240.0, 560.0) if scenario == "slow" else rng.uniform(12.0, 38.0)
    db_span = _make_span(
        rng,
        trace_id=trace_id,
        parent_span_id=order_id_span,
        service="order-service",
        operation="db.insert_order",
        start_time=db_start,
        duration_ms=db_dur,
        attributes={"db.system": "postgresql", "db.operation": "INSERT", "order.id": order_id},
    )
    spans.append(db_span)

    if scenario == "slow":
        logs.append(
            _make_log(
                timestamp=_add_ms(db_start, db_dur * 0.8),
                service="order-service",
                level="WARN",
                message=f"Slow DB insert for {order_id} ({round(db_dur, 1)} ms)",
                trace_id=trace_id,
                span_id=db_span["span_id"],
                attributes={"threshold_ms": 200, "order_id": order_id},
            )
        )

    pay_start = _add_ms(db_start, db_dur + rng.uniform(3.0, 8.0))
    pay_error = scenario == "error"
    err_type = rng.choice(["CardDeclined", "UpstreamGatewayTimeout", "InsufficientFunds"]) if pay_error else ""
    pay_dur = rng.uniform(140.0, 420.0) if pay_error else rng.uniform(35.0, 110.0)
    pay_attrs: dict[str, Any] = {"payment.provider": "razorpay-sim", "amount_inr": amount_inr}
    if pay_error:
        pay_attrs["error.type"] = err_type

    pay_span = _make_span(
        rng,
        trace_id=trace_id,
        parent_span_id=order_id_span,
        service="payment-service",
        operation="charge_card",
        start_time=pay_start,
        duration_ms=pay_dur,
        status="ERROR" if pay_error else "OK",
        attributes=pay_attrs,
    )
    spans.append(pay_span)
    logs.append(
        _make_log(
            timestamp=_add_ms(pay_start, pay_dur * (0.85 if pay_error else 0.7)),
            service="payment-service",
            level="ERROR" if pay_error else "INFO",
            message=(
                f"Charge failed for {order_id}: {err_type}"
                if pay_error
                else f"Captured INR {amount_inr} for {order_id}"
            ),
            trace_id=trace_id,
            span_id=pay_span["span_id"],
            attributes={"error_type": err_type, "amount_inr": amount_inr} if pay_error else {"amount_inr": amount_inr},
        )
    )

    order_dur = (pay_start - order_start).total_seconds() * 1000.0 + pay_dur + rng.uniform(4.0, 10.0)
    spans.append(
        {
            "span_id": order_id_span,
            "trace_id": trace_id,
            "parent_span_id": root_id,
            "service_name": "order-service",
            "operation_name": "create_order",
            "start_time": order_start.isoformat(),
            "duration_ms": round(order_dur, 2),
            "status": "ERROR" if pay_error else "OK",
            "attributes": {"order.id": order_id, "user.id": user_id},
        }
    )
    if pay_error:
        logs.append(
            _make_log(
                timestamp=_add_ms(order_start, order_dur - 2.0),
                service="order-service",
                level="WARN",
                message=f"Rolling back pending order {order_id} after payment error",
                trace_id=trace_id,
                span_id=order_id_span,
                attributes={"order_id": order_id},
            )
        )

    root_dur = (order_start - trace_start).total_seconds() * 1000.0 + order_dur + rng.uniform(3.0, 8.0)
    http_code = 502 if pay_error else 201
    spans.append(
        {
            "span_id": root_id,
            "trace_id": trace_id,
            "parent_span_id": None,
            "service_name": "api-gateway",
            "operation_name": "POST /checkout",
            "start_time": trace_start.isoformat(),
            "duration_ms": round(root_dur, 2),
            "status": "ERROR" if pay_error else "OK",
            "attributes": {"http.method": "POST", "http.route": "/checkout", "http.status_code": http_code},
        }
    )
    logs.append(
        _make_log(
            timestamp=_add_ms(trace_start, 1.0),
            service="api-gateway",
            level="INFO",
            message=f"Checkout request received from {user_id}",
            trace_id=trace_id,
            span_id=root_id,
            attributes={"user_id": user_id},
        )
    )
    if pay_error:
        logs.append(
            _make_log(
                timestamp=_add_ms(trace_start, root_dur - 1.0),
                service="api-gateway",
                level="ERROR",
                message=f"POST /checkout failed with HTTP {http_code} for {order_id}",
                trace_id=trace_id,
                span_id=root_id,
                attributes={"http_status": http_code, "order_id": order_id},
            )
        )
    return trace_id, spans, logs


def _build_list_orders_trace(
    rng: random.Random,
    trace_start: datetime,
    scenario: str,
) -> tuple[str, list[dict[str, Any]], list[dict[str, Any]]]:
    trace_id = _make_id(rng, "tr", 16)
    user_id = f"usr-{rng.randint(100, 999)}"
    spans: list[dict[str, Any]] = []
    logs: list[dict[str, Any]] = []

    root_id = _make_id(rng, "sp", 12)
    auth_start = _add_ms(trace_start, rng.uniform(1.5, 4.5))
    auth_dur = rng.uniform(7.0, 20.0)
    spans.append(
        _make_span(
            rng,
            trace_id=trace_id,
            parent_span_id=root_id,
            service="auth-service",
            operation="verify_token",
            start_time=auth_start,
            duration_ms=auth_dur,
            attributes={"user.id": user_id},
        )
    )

    order_start = _add_ms(auth_start, auth_dur + rng.uniform(1.5, 4.0))
    order_id_span = _make_id(rng, "sp", 12)
    db_start = _add_ms(order_start, rng.uniform(2.0, 6.0))
    is_error = scenario == "error"
    is_slow = scenario == "slow"
    db_dur = (
        rng.uniform(210.0, 500.0)
        if is_slow
        else rng.uniform(80.0, 180.0)
        if is_error
        else rng.uniform(10.0, 35.0)
    )
    db_span = _make_span(
        rng,
        trace_id=trace_id,
        parent_span_id=order_id_span,
        service="order-service",
        operation="db.select_orders",
        start_time=db_start,
        duration_ms=db_dur,
        status="ERROR" if is_error else "OK",
        attributes={"db.system": "postgresql", "db.operation": "SELECT", "user.id": user_id},
    )
    spans.append(db_span)

    if is_error:
        logs.append(
            _make_log(
                timestamp=_add_ms(db_start, db_dur * 0.9),
                service="order-service",
                level="ERROR",
                message="Database connection pool exhausted during SELECT orders",
                trace_id=trace_id,
                span_id=db_span["span_id"],
                attributes={"error_type": "PoolTimeout"},
            )
        )
    elif is_slow:
        logs.append(
            _make_log(
                timestamp=_add_ms(db_start, db_dur * 0.85),
                service="order-service",
                level="WARN",
                message=f"Slow query detected on orders ({round(db_dur, 1)} ms)",
                trace_id=trace_id,
                span_id=db_span["span_id"],
                attributes={"threshold_ms": 200},
            )
        )

    order_dur = (db_start - order_start).total_seconds() * 1000.0 + db_dur + rng.uniform(2.5, 7.0)
    spans.append(
        {
            "span_id": order_id_span,
            "trace_id": trace_id,
            "parent_span_id": root_id,
            "service_name": "order-service",
            "operation_name": "list_orders",
            "start_time": order_start.isoformat(),
            "duration_ms": round(order_dur, 2),
            "status": "ERROR" if is_error else "OK",
            "attributes": {"user.id": user_id},
        }
    )

    root_dur = (order_start - trace_start).total_seconds() * 1000.0 + order_dur + rng.uniform(2.0, 6.0)
    http_code = 503 if is_error else 200
    spans.append(
        {
            "span_id": root_id,
            "trace_id": trace_id,
            "parent_span_id": None,
            "service_name": "api-gateway",
            "operation_name": "GET /orders",
            "start_time": trace_start.isoformat(),
            "duration_ms": round(root_dur, 2),
            "status": "ERROR" if is_error else "OK",
            "attributes": {"http.method": "GET", "http.route": "/orders", "http.status_code": http_code},
        }
    )
    logs.append(
        _make_log(
            timestamp=_add_ms(trace_start, root_dur - 1.0),
            service="api-gateway",
            level="ERROR" if is_error else "INFO",
            message=f"GET /orders responded {http_code} for {user_id}",
            trace_id=trace_id,
            span_id=root_id,
            attributes={"http_status": http_code},
        )
    )
    return trace_id, spans, logs


def _build_login_trace(
    rng: random.Random,
    trace_start: datetime,
    scenario: str,
) -> tuple[str, list[dict[str, Any]], list[dict[str, Any]]]:
    trace_id = _make_id(rng, "tr", 16)
    email = f"user{rng.randint(1, 50)}@example.com"
    spans: list[dict[str, Any]] = []
    logs: list[dict[str, Any]] = []

    root_id = _make_id(rng, "sp", 12)
    auth_start = _add_ms(trace_start, rng.uniform(1.5, 5.0))
    auth_id = _make_id(rng, "sp", 12)
    db_start = _add_ms(auth_start, rng.uniform(2.0, 5.0))
    is_error = scenario == "error"
    is_slow = scenario == "slow"
    db_dur = rng.uniform(160.0, 320.0) if is_slow else rng.uniform(8.0, 22.0)

    spans.append(
        _make_span(
            rng,
            trace_id=trace_id,
            parent_span_id=auth_id,
            service="auth-service",
            operation="db.select_user",
            start_time=db_start,
            duration_ms=db_dur,
            attributes={"db.system": "postgresql", "db.operation": "SELECT"},
        )
    )

    auth_dur = (db_start - auth_start).total_seconds() * 1000.0 + db_dur + rng.uniform(6.0, 18.0)
    spans.append(
        {
            "span_id": auth_id,
            "trace_id": trace_id,
            "parent_span_id": root_id,
            "service_name": "auth-service",
            "operation_name": "authenticate_user",
            "start_time": auth_start.isoformat(),
            "duration_ms": round(auth_dur, 2),
            "status": "ERROR" if is_error else "OK",
            "attributes": {"user.email": email},
        }
    )
    logs.append(
        _make_log(
            timestamp=_add_ms(auth_start, auth_dur - 1.5),
            service="auth-service",
            level="ERROR" if is_error else "INFO",
            message=(
                f"Login failed for {email}: invalid credentials"
                if is_error
                else f"Issued access token for {email}"
            ),
            trace_id=trace_id,
            span_id=auth_id,
            attributes={"reason": "invalid_password"} if is_error else {},
        )
    )

    root_dur = (auth_start - trace_start).total_seconds() * 1000.0 + auth_dur + rng.uniform(2.0, 5.0)
    http_code = 401 if is_error else 200
    spans.append(
        {
            "span_id": root_id,
            "trace_id": trace_id,
            "parent_span_id": None,
            "service_name": "api-gateway",
            "operation_name": "POST /auth/login",
            "start_time": trace_start.isoformat(),
            "duration_ms": round(root_dur, 2),
            "status": "ERROR" if is_error else "OK",
            "attributes": {"http.method": "POST", "http.route": "/auth/login", "http.status_code": http_code},
        }
    )
    return trace_id, spans, logs


def build_traffic(
    *,
    num_traces: int,
    window_minutes: int,
    error_rate: float,
    slow_rate: float,
    seed: int | None = None,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, int], list[str]]:
    rng = random.Random(seed)
    now = datetime.now(timezone.utc)
    max_offset_sec = max(window_minutes * 60, 10)

    all_spans: list[dict[str, Any]] = []
    all_logs: list[dict[str, Any]] = []
    trace_ids: list[str] = []
    counts = {"traces": num_traces, "ok": 0, "slow": 0, "error": 0}

    for _ in range(num_traces):
        trace_start = now - timedelta(seconds=rng.uniform(2.0, max_offset_sec))
        roll = rng.random()
        if roll < error_rate:
            scenario = "error"
        elif roll < error_rate + slow_rate:
            scenario = "slow"
        else:
            scenario = "ok"
        counts[scenario] += 1

        route_roll = rng.random()
        if route_roll < 0.55:
            tid, spans, logs = _build_checkout_trace(rng, trace_start, scenario)
        elif route_roll < 0.85:
            tid, spans, logs = _build_list_orders_trace(rng, trace_start, scenario)
        else:
            tid, spans, logs = _build_login_trace(rng, trace_start, scenario)

        trace_ids.append(tid)
        all_spans.extend(spans)
        all_logs.extend(logs)

    bg_events = [
        ("auth-service", "INFO", f"Expired session cleanup removed {rng.randint(4, 28)} tokens"),
        ("api-gateway", "INFO", "Upstream route table refreshed"),
        ("payment-service", "WARN", f"Retry queue depth briefly reached {rng.randint(3, 12)} items"),
    ]
    svc, level, msg = rng.choice(bg_events)
    all_logs.append(
        _make_log(
            timestamp=now - timedelta(seconds=rng.uniform(1.0, max_offset_sec)),
            service=svc,
            level=level,
            message=msg,
            attributes={"source": "background"},
        )
    )
    return all_spans, all_logs, counts, trace_ids
