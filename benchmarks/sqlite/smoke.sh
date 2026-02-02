#!/usr/bin/env bash
# Smoke test for SQLite
uv run --directory . python3 ./create_sqlite_db.py --data /tmp/joined_sample.csv --db /tmp/joined_smoke.db
uv run --directory . python3 ./benchmark_sqlite.py --db /tmp/joined_smoke.db --queries-per-worker 5 --workers 2 --repeats 1 --out-dir bench_results/sqlite/smoke
