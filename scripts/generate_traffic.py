#!/usr/bin/env python3
"""Emit sample multi-service traffic into TraceLite over HTTP."""

from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

REPO_ROOT = Path(__file__).resolve().parent.parent
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from app.demo import build_traffic  # noqa: E402


def post_in_batches(base_url: str, path: str, items: list[dict[str, Any]], batch_size: int = 100) -> int:
    url = f"{base_url.rstrip('/')}{path}"
    total = 0
    for i in range(0, len(items), batch_size):
        chunk = items[i : i + batch_size]
        body = json.dumps(chunk).encode("utf-8")
        req = urllib.request.Request(
            url,
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            total += int(data.get("ingested", len(chunk)))
    return total


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Emit sample multi-service traffic into TraceLite.")
    parser.add_argument("--url", default="http://localhost:8000", help="TraceLite base URL")
    parser.add_argument("--traces", type=int, default=40, help="Number of traces to generate")
    parser.add_argument("--window-minutes", type=int, default=25, help="Spread timestamps across last N minutes")
    parser.add_argument("--error-rate", type=float, default=0.18, help="Fraction of error traces (0.0 - 1.0)")
    parser.add_argument("--slow-rate", type=float, default=0.18, help="Fraction of slow traces (0.0 - 1.0)")
    parser.add_argument("--seed", type=int, default=None, help="Optional RNG seed for reproducible output")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    if args.traces <= 0:
        print("Error: --traces must be > 0", file=sys.stderr)
        return 1
    if args.error_rate < 0 or args.slow_rate < 0 or (args.error_rate + args.slow_rate) > 1.0:
        print("Error: --error-rate and --slow-rate must be >= 0 and sum to <= 1.0", file=sys.stderr)
        return 1

    spans, logs, counts, _ = build_traffic(
        num_traces=args.traces,
        window_minutes=args.window_minutes,
        error_rate=args.error_rate,
        slow_rate=args.slow_rate,
        seed=args.seed,
    )

    try:
        ingested_spans = post_in_batches(args.url, "/api/v1/spans", spans)
        ingested_logs = post_in_batches(args.url, "/api/v1/logs", logs)
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        print(f"HTTP error {exc.code}: {detail}", file=sys.stderr)
        return 1
    except urllib.error.URLError as exc:
        print(f"Could not reach TraceLite at {args.url}: {exc.reason}", file=sys.stderr)
        return 1

    print(
        f"Generated {counts['traces']} traces "
        f"(ok={counts['ok']}, slow={counts['slow']}, error={counts['error']}) -> "
        f"ingested {ingested_spans} spans, {ingested_logs} logs into {args.url}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
