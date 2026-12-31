# TraceLite

A lightweight, self-hosted log and distributed trace explorer built with **FastAPI**, **PostgreSQL 16**, **Docker Compose**, and a zero-build **HTML/CSS/JS** web UI.

## Features
- **HTTP Ingestion API:** Single and batch ingestion for structured JSON logs (`POST /api/v1/logs`) and trace spans (`POST /api/v1/spans`) with Pydantic validation and idempotent span writes (`ON CONFLICT DO NOTHING`).
- **Trace & Log Correlation:** Links logs and parent-child spans by `trace_id`, highlighting logs tied to a selected `span_id`.
- **Service Metrics:** Computes request count, error count, error rate (`%`), and `P50 / P95 / P99` latency percentiles per service using PostgreSQL `PERCENTILE_CONT`.
- **Command Centre UI:** 4-view interface (**Command Centre**, **Trace Explorer**, **Log Stream**, **Service Metrics**) with a live SVG service topology map, activity feed, span waterfall, attribute inspector, and topbar error filter shortcut.
- **One-Click & CLI Demo Traffic:** Click **Generate traffic** in the UI (`POST /api/v1/demo/generate`) or run `scripts/generate_traffic.py` to emit multi-service traces (`api-gateway`, `auth-service`, `order-service`, `payment-service`) using shared logic in `app/demo.py`.

## Screenshots

### Command Centre
![TraceLite Command Centre](docs/screenshots/01-command-centre.png)

### Trace Explorer & Span Waterfall
![TraceLite Trace Explorer](docs/screenshots/02-trace-explorer.png)

### Log Stream
![TraceLite Log Stream](docs/screenshots/03-log-stream.png)

### Service Metrics
![TraceLite Service Metrics](docs/screenshots/04-service-metrics.png)

## Quick Start
```bash
cp .env.example .env
docker compose up -d --build
```
Open **`http://localhost:8000`** and click **Generate traffic** in the top-right corner to emit 10 sample traces (normal, slow DB, and error cascades) with correlated logs.

Optional CLI emitter (posts over HTTP to the ingestion endpoints):
```bash
python3 scripts/generate_traffic.py --traces 40 --seed 42
```

## API Endpoints
| Method | Path | Description |
|---|---|---|
| `GET` | `/health` | App version and PostgreSQL connectivity check |
| `POST` | `/api/v1/spans` | Ingest one span or a batch of spans |
| `POST` | `/api/v1/logs` | Ingest one log or a batch of logs |
| `POST` | `/api/v1/demo/generate` | Emit 1–50 sample multi-service traces & logs |
| `GET` | `/api/v1/traces` | List traces (`service`, `status`, `min_duration_ms`, `since_minutes`, `limit`) |
| `GET` | `/api/v1/traces/{trace_id}` | Full span list and correlated logs for a trace |
| `GET` | `/api/v1/logs` | Search logs (`service`, `level`, `trace_id`, `q`, `since_minutes`, `limit`) |
| `GET` | `/api/v1/metrics/services` | Per-service request count, error rate, and P50/P95/P99 latency |

Interactive OpenAPI docs: `http://localhost:8000/docs`.

## Testing
```bash
docker compose exec app pytest -v
```

## Project Structure
```text
tracelite/
├── docker-compose.yml
├── Dockerfile
├── requirements.txt
├── .env.example
├── sql/schema.sql
├── docs/
│   └── screenshots/
├── app/
│   ├── main.py              # FastAPI app + static UI mount
│   ├── config.py            # Environment settings
│   ├── db.py                # psycopg connection pool
│   ├── schemas.py           # Pydantic request/response models
│   ├── demo.py              # Shared traffic generator
│   ├── routes/
│   │   ├── health.py
│   │   ├── ingest.py        # /spans, /logs, /demo/generate
│   │   ├── query.py         # /traces, /traces/{trace_id}, /logs
│   │   └── metrics.py       # /metrics/services
│   └── static/
│       ├── index.html
│       ├── styles.css
│       └── app.js
├── scripts/
│   └── generate_traffic.py  # CLI HTTP traffic emitter
└── tests/
    ├── conftest.py
    ├── test_ingest.py
    ├── test_query.py
    ├── test_metrics.py
    ├── test_demo.py
    └── test_ui.py
```

## Scope & Non-Goals (v0.6.0)
Excludes Kafka, ClickHouse, Redis, Kubernetes, authentication, and OpenTelemetry gRPC collectors to keep the stack lean on modest hardware.

## Stop / Clean Up
```bash
docker compose down      # Stop containers, keep database volume
docker compose down -v   # Stop containers and wipe database volume
```
