#!/usr/bin/env bash
# Smoke test for Postgres (requires a local testdb)
uv sync
uv run --directory . python3 ./benchmark_postgres.py --host localhost --db testdb --user postgres --password postgres --queries-per-worker 5 --workers 2 --repeats 1 --out-dir bench_results/postgres/smoke
