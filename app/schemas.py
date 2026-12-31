from datetime import datetime, timezone
from typing import Any, Literal

from pydantic import BaseModel, Field, model_validator


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class SpanIn(BaseModel):
    span_id: str = Field(..., min_length=1, max_length=128)
    trace_id: str = Field(..., min_length=1, max_length=128)
    parent_span_id: str | None = Field(default=None, max_length=128)
    service_name: str = Field(..., min_length=1, max_length=128)
    operation_name: str = Field(..., min_length=1, max_length=256)
    start_time: datetime = Field(default_factory=utc_now)
    duration_ms: float = Field(..., ge=0)
    status: Literal["OK", "ERROR"] = "OK"
    attributes: dict[str, Any] = Field(default_factory=dict)


class SpanOut(SpanIn):
    pass


class LogIn(BaseModel):
    timestamp: datetime = Field(default_factory=utc_now)
    service_name: str = Field(..., min_length=1, max_length=128)
    level: Literal["DEBUG", "INFO", "WARN", "ERROR"] = "INFO"
    message: str = Field(..., min_length=1)
    trace_id: str | None = Field(default=None, max_length=128)
    span_id: str | None = Field(default=None, max_length=128)
    attributes: dict[str, Any] = Field(default_factory=dict)


class LogOut(LogIn):
    id: int


class IngestResponse(BaseModel):
    status: str = "accepted"
    ingested: int


class TraceSummary(BaseModel):
    trace_id: str
    root_service: str
    root_operation: str
    start_time: datetime
    total_duration_ms: float
    span_count: int
    error_count: int
    status: Literal["OK", "ERROR"]


class TraceDetail(BaseModel):
    trace_id: str
    start_time: datetime | None
    total_duration_ms: float
    spans: list[SpanOut]
    logs: list[LogOut]


class ServiceMetrics(BaseModel):
    service_name: str
    request_count: int
    error_count: int
    error_rate_pct: float
    p50_ms: float
    p95_ms: float
    p99_ms: float


class DemoGenerateRequest(BaseModel):
    traces: int = Field(default=10, ge=1, le=50)
    window_minutes: int = Field(default=10, ge=1, le=1440)
    error_rate: float = Field(default=0.2, ge=0.0, le=1.0)
    slow_rate: float = Field(default=0.2, ge=0.0, le=1.0)
    seed: int | None = None

    @model_validator(mode="after")
    def validate_rates(self) -> "DemoGenerateRequest":
        if self.error_rate + self.slow_rate > 1.0:
            raise ValueError("error_rate + slow_rate must be <= 1.0")
        return self


class DemoGenerateResponse(BaseModel):
    status: str = "generated"
    traces_created: int
    ok_traces: int
    slow_traces: int
    error_traces: int
    ingested_spans: int
    ingested_logs: int
    trace_ids: list[str]
