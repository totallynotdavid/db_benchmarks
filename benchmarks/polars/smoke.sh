#!/usr/bin/env bash
# Smoke test for Polars (run via project env managed by uv)
uv sync --extra polars-extras
uv run --directory . python3 ./benchmark_polars.py --data /mnt/f/TransferNow-20260129fJbuyKb1/bench_samples/joined_sample.parquet --workers 2 --queries-per-worker 5 --repeats 1 --out-dir bench_results/polars/smoke
