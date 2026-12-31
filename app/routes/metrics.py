from fastapi import APIRouter, Query

from app.db import pool
from app.schemas import ServiceMetrics

router = APIRouter(prefix="/api/v1/metrics", tags=["metrics"])


@router.get("/services", response_model=list[ServiceMetrics])
def get_service_metrics(
    since_minutes: int = Query(default=60, ge=1, le=43200),
) -> list[ServiceMetrics]:
    sql = """
        SELECT
            service_name,
            COUNT(*)::int AS request_count,
            COUNT(*) FILTER (WHERE status = 'ERROR')::int AS error_count,
            ROUND(
                (COUNT(*) FILTER (WHERE status = 'ERROR')::numeric * 100.0 / NULLIF(COUNT(*), 0)),
                2
            )::double precision AS error_rate_pct,
            ROUND(
                (PERCENTILE_CONT(0.50) WITHIN GROUP (ORDER BY duration_ms))::numeric,
                2
            )::double precision AS p50_ms,
            ROUND(
                (PERCENTILE_CONT(0.95) WITHIN GROUP (ORDER BY duration_ms))::numeric,
                2
            )::double precision AS p95_ms,
            ROUND(
                (PERCENTILE_CONT(0.99) WITHIN GROUP (ORDER BY duration_ms))::numeric,
                2
            )::double precision AS p99_ms
        FROM spans
        WHERE start_time >= NOW() - (%s * INTERVAL '1 minute')
        GROUP BY service_name
        ORDER BY request_count DESC, service_name ASC;
    """

    with pool.connection() as conn:
        with conn.cursor() as cur:
            cur.execute(sql, (since_minutes,))
            rows = cur.fetchall()

    return [ServiceMetrics(**row) for row in rows]
