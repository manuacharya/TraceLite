from collections.abc import Sequence

from fastapi import APIRouter, Body, HTTPException, status
from psycopg.types.json import Jsonb

from app.db import pool
from app.demo import build_traffic
from app.schemas import (
    DemoGenerateRequest,
    DemoGenerateResponse,
    IngestResponse,
    LogIn,
    SpanIn,
)

router = APIRouter(prefix="/api/v1", tags=["ingest"])


def insert_spans(spans: Sequence[SpanIn]) -> int:
    rows = [
        (
            s.span_id,
            s.trace_id,
            s.parent_span_id,
            s.service_name,
            s.operation_name,
            s.start_time,
            s.duration_ms,
            s.status,
            Jsonb(s.attributes),
        )
        for s in spans
    ]
    with pool.connection() as conn:
        with conn.cursor() as cur:
            cur.executemany(
                """
                INSERT INTO spans (
                    span_id, trace_id, parent_span_id, service_name,
                    operation_name, start_time, duration_ms, status, attributes
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                ON CONFLICT (span_id) DO NOTHING;
                """,
                rows,
            )
        conn.commit()
    return len(spans)


def insert_logs(logs: Sequence[LogIn]) -> int:
    rows = [
        (
            log.timestamp,
            log.service_name,
            log.level,
            log.message,
            log.trace_id,
            log.span_id,
            Jsonb(log.attributes),
        )
        for log in logs
    ]
    with pool.connection() as conn:
        with conn.cursor() as cur:
            cur.executemany(
                """
                INSERT INTO logs (
                    timestamp, service_name, level, message,
                    trace_id, span_id, attributes
                )
                VALUES (%s, %s, %s, %s, %s, %s, %s);
                """,
                rows,
            )
        conn.commit()
    return len(logs)


@router.post("/spans", response_model=IngestResponse, status_code=status.HTTP_201_CREATED)
def ingest_spans(payload: SpanIn | list[SpanIn]) -> IngestResponse:
    spans = payload if isinstance(payload, list) else [payload]
    if not spans:
        raise HTTPException(status_code=422, detail="Span batch cannot be empty")
    return IngestResponse(ingested=insert_spans(spans))


@router.post("/logs", response_model=IngestResponse, status_code=status.HTTP_201_CREATED)
def ingest_logs(payload: LogIn | list[LogIn]) -> IngestResponse:
    logs = payload if isinstance(payload, list) else [payload]
    if not logs:
        raise HTTPException(status_code=422, detail="Log batch cannot be empty")
    return IngestResponse(ingested=insert_logs(logs))


@router.post(
    "/demo/generate",
    response_model=DemoGenerateResponse,
    status_code=status.HTTP_201_CREATED,
)
def generate_demo_traffic(
    payload: DemoGenerateRequest = Body(default_factory=DemoGenerateRequest),
) -> DemoGenerateResponse:
    raw_spans, raw_logs, counts, trace_ids = build_traffic(
        num_traces=payload.traces,
        window_minutes=payload.window_minutes,
        error_rate=payload.error_rate,
        slow_rate=payload.slow_rate,
        seed=payload.seed,
    )
    spans = [SpanIn(**item) for item in raw_spans]
    logs = [LogIn(**item) for item in raw_logs]

    return DemoGenerateResponse(
        traces_created=counts["traces"],
        ok_traces=counts["ok"],
        slow_traces=counts["slow"],
        error_traces=counts["error"],
        ingested_spans=insert_spans(spans),
        ingested_logs=insert_logs(logs),
        trace_ids=trace_ids,
    )
