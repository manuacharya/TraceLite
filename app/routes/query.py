from typing import Literal

from fastapi import APIRouter, HTTPException, Query

from app.db import pool
from app.schemas import LogOut, SpanOut, TraceDetail, TraceSummary

router = APIRouter(prefix="/api/v1", tags=["query"])


@router.get("/traces", response_model=list[TraceSummary])
def list_traces(
    service: str | None = Query(default=None),
    status: Literal["OK", "ERROR"] | None = Query(default=None),
    min_duration_ms: float | None = Query(default=None, ge=0),
    since_minutes: int = Query(default=60, ge=1, le=43200),
    limit: int = Query(default=50, ge=1, le=200),
) -> list[TraceSummary]:
    conditions = ["1=1"]
    params: list[object] = [since_minutes]

    if service:
        conditions.append(
            "EXISTS (SELECT 1 FROM spans s WHERE s.trace_id = b.trace_id AND s.service_name = %s)"
        )
        params.append(service)

    if status == "ERROR":
        conditions.append("b.error_count > 0")
    elif status == "OK":
        conditions.append("b.error_count = 0")

    if min_duration_ms is not None:
        conditions.append(
            "(EXTRACT(EPOCH FROM (b.trace_end - b.trace_start)) * 1000.0) >= %s"
        )
        params.append(min_duration_ms)

    params.append(limit)
    where_clause = " AND ".join(conditions)

    sql = f"""
        WITH span_bounds AS (
            SELECT
                trace_id,
                MIN(start_time) AS trace_start,
                MAX(start_time + (duration_ms * INTERVAL '1 millisecond')) AS trace_end,
                COUNT(*) AS span_count,
                COUNT(*) FILTER (WHERE status = 'ERROR') AS error_count
            FROM spans
            WHERE start_time >= NOW() - (%s * INTERVAL '1 minute')
            GROUP BY trace_id
        ),
        root_spans AS (
            SELECT DISTINCT ON (trace_id)
                trace_id,
                service_name AS root_service,
                operation_name AS root_operation
            FROM spans
            ORDER BY trace_id, (parent_span_id IS NOT NULL), start_time ASC
        )
        SELECT
            b.trace_id,
            r.root_service,
            r.root_operation,
            b.trace_start AS start_time,
            ROUND((EXTRACT(EPOCH FROM (b.trace_end - b.trace_start)) * 1000.0)::numeric, 2)::double precision AS total_duration_ms,
            b.span_count,
            b.error_count,
            CASE WHEN b.error_count > 0 THEN 'ERROR' ELSE 'OK' END AS status
        FROM span_bounds b
        JOIN root_spans r ON r.trace_id = b.trace_id
        WHERE {where_clause}
        ORDER BY b.trace_start DESC
        LIMIT %s;
    """

    with pool.connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            rows = cur.fetchall()

    return [TraceSummary(**row) for row in rows]


@router.get("/traces/{trace_id}", response_model=TraceDetail)
def get_trace_detail(trace_id: str) -> TraceDetail:
    with pool.connection() as conn:
        with conn.cursor() as cur:
            cur.execute(
                """
                SELECT
                    span_id, trace_id, parent_span_id, service_name,
                    operation_name, start_time, duration_ms, status, attributes
                FROM spans
                WHERE trace_id = %s
                ORDER BY start_time ASC, span_id ASC;
                """,
                (trace_id,),
            )
            span_rows = cur.fetchall()

            cur.execute(
                """
                SELECT
                    id, timestamp, service_name, level, message,
                    trace_id, span_id, attributes
                FROM logs
                WHERE trace_id = %s
                ORDER BY timestamp ASC, id ASC;
                """,
                (trace_id,),
            )
            log_rows = cur.fetchall()

    if not span_rows and not log_rows:
        raise HTTPException(status_code=404, detail=f"Trace '{trace_id}' not found")

    spans = [SpanOut(**row) for row in span_rows]
    logs = [LogOut(**row) for row in log_rows]

    start_time = None
    total_duration_ms = 0.0
    if spans:
        start_time = min(s.start_time for s in spans)
        end_ms = max(
            (s.start_time - start_time).total_seconds() * 1000.0 + s.duration_ms
            for s in spans
        )
        total_duration_ms = round(end_ms, 2)

    return TraceDetail(
        trace_id=trace_id,
        start_time=start_time,
        total_duration_ms=total_duration_ms,
        spans=spans,
        logs=logs,
    )


@router.get("/logs", response_model=list[LogOut])
def search_logs(
    service: str | None = Query(default=None),
    level: Literal["DEBUG", "INFO", "WARN", "ERROR"] | None = Query(default=None),
    trace_id: str | None = Query(default=None),
    q: str | None = Query(default=None),
    since_minutes: int = Query(default=60, ge=1, le=43200),
    limit: int = Query(default=100, ge=1, le=500),
) -> list[LogOut]:
    conditions = ["timestamp >= NOW() - (%s * INTERVAL '1 minute')"]
    params: list[object] = [since_minutes]

    if service:
        conditions.append("service_name = %s")
        params.append(service)

    if level:
        conditions.append("level = %s")
        params.append(level)

    if trace_id:
        conditions.append("trace_id = %s")
        params.append(trace_id)

    if q:
        conditions.append("message ILIKE %s")
        params.append(f"%{q}%")

    params.append(limit)
    where_clause = " AND ".join(conditions)

    sql = f"""
        SELECT
            id, timestamp, service_name, level, message,
            trace_id, span_id, attributes
        FROM logs
        WHERE {where_clause}
        ORDER BY timestamp DESC, id DESC
        LIMIT %s;
    """

    with pool.connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, params)
            rows = cur.fetchall()

    return [LogOut(**row) for row in rows]
