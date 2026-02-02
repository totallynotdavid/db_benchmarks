#!/usr/bin/env bash
# Smoke test for Python in-memory benchmark
uv sync
uv run --directory . python3 ./benchmark_python_inmem.py --data /mnt/f/TransferNow-20260129fJbuyKb1/bench_samples/joined_sample.csv --queries-per-worker 5 --workers 2 --repeats 1 --out-dir bench_results/python/smoke
