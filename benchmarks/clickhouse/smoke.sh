#!/usr/bin/env bash
# Smoke for ClickHouse (requires ClickHouse server)
uv sync
uv run --directory . python3 ./benchmark_clickhouse.py --host localhost --port 8123 --queries-per-worker 5 --workers 2 --repeats 1 --out-dir bench_results/clickhouse/smoke
