CREATE TABLE IF NOT EXISTS spans (
    span_id TEXT PRIMARY KEY,
    trace_id TEXT NOT NULL,
    parent_span_id TEXT,
    service_name TEXT NOT NULL,
    operation_name TEXT NOT NULL,
    start_time TIMESTAMPTZ NOT NULL,
    duration_ms DOUBLE PRECISION NOT NULL CHECK (duration_ms >= 0),
    status TEXT NOT NULL CHECK (status IN ('OK', 'ERROR')),
    attributes JSONB NOT NULL DEFAULT '{}'::jsonb
);

CREATE INDEX IF NOT EXISTS idx_spans_trace_id_start_time
    ON spans (trace_id, start_time);

CREATE INDEX IF NOT EXISTS idx_spans_service_start_time
    ON spans (service_name, start_time DESC);

CREATE INDEX IF NOT EXISTS idx_spans_start_time
    ON spans (start_time DESC);

CREATE TABLE IF NOT EXISTS logs (
    id BIGSERIAL PRIMARY KEY,
    timestamp TIMESTAMPTZ NOT NULL,
    service_name TEXT NOT NULL,
    level TEXT NOT NULL CHECK (level IN ('DEBUG', 'INFO', 'WARN', 'ERROR')),
    message TEXT NOT NULL,
    trace_id TEXT,
    span_id TEXT,
    attributes JSONB NOT NULL DEFAULT '{}'::jsonb
);

CREATE INDEX IF NOT EXISTS idx_logs_trace_id_timestamp
    ON logs (trace_id, timestamp);

CREATE INDEX IF NOT EXISTS idx_logs_service_level_timestamp
    ON logs (service_name, level, timestamp DESC);

CREATE INDEX IF NOT EXISTS idx_logs_timestamp
    ON logs (timestamp DESC);
