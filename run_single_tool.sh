#!/usr/bin/env bash
set -e

TOOL=$1
DATA="joined_full.csv"
OUT_DIR="bench_results/sweep"
REPEATS=3
QUERIES=1000

if [ -z "$TOOL" ]; then
    echo "Usage: $0 <tool>"
    exit 1
fi

mkdir -p "$OUT_DIR"
echo "=== Benchmarking $TOOL (Isolated) ==="

for WORKERS in 1 2 4 8 16; do
    echo "Processing Concurrency: $WORKERS"
    
    if [ "$TOOL" == "rust" ]; then
        ./benchmarks/rust/rust_simple/target/release/rust_bench --data "$DATA" --workers $WORKERS --queries-per-worker $QUERIES --repeats $REPEATS --out-dir "$OUT_DIR"
    elif [ "$TOOL" == "go" ]; then
        ./benchmarks/go/go_bench --data "$DATA" --workers $WORKERS --queries-per-worker $QUERIES --repeats $REPEATS --out-dir "$OUT_DIR"
    elif [ "$TOOL" == "sqlite" ]; then
        uv run python3 benchmarks/sqlite/benchmark_sqlite.py --db "joined.db" --workers $WORKERS --queries-per-worker $QUERIES --repeats $REPEATS --out-dir "$OUT_DIR"
    elif [ "$TOOL" == "postgres" ]; then
        uv run python3 benchmarks/postgres/benchmark_postgres.py --host localhost --db testdb --workers $WORKERS --queries-per-worker $QUERIES --repeats $REPEATS --out-dir "$OUT_DIR"
    elif [ "$TOOL" == "clickhouse" ]; then
        uv run python3 benchmarks/clickhouse/benchmark_clickhouse_flat.py --host localhost --port 8123 --workers $WORKERS --queries-per-worker $QUERIES --repeats $REPEATS --out-dir "$OUT_DIR"
    elif [ "$TOOL" == "python" ]; then
        uv run python3 benchmarks/python/benchmark_python_inmem.py --data "$DATA" --workers $WORKERS --queries-per-worker $QUERIES --repeats $REPEATS --out-dir "$OUT_DIR"
    elif [ "$TOOL" == "polars" ]; then
        uv run python3 benchmarks/polars/benchmark_polars.py --data "$DATA" --workers $WORKERS --queries-per-worker $QUERIES --repeats $REPEATS --out-dir "$OUT_DIR"
    fi
    
    # Simple sleep to let system settle
    sleep 2
done

echo "=== $TOOL Done ==="
