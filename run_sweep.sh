#!/usr/bin/env bash
set -e

# Configuration
DATA="joined_full.csv"
OUT_DIR="bench_results/sweep"
REPEATS=3
QUERIES=1000  # queries per worker

mkdir -p "$OUT_DIR"

echo "=== Starting Benchmark Sweep ==="
echo "Data: $DATA"
echo "Repeats: $REPEATS"
echo "Queries per worker: $QUERIES"

# Ensure tools are built
echo "Building Rust..."
(cd benchmarks/rust/rust_simple && cargo build --release)
echo "Building Go..."
(cd benchmarks/go && go build -o go_bench benchmark_go_inmem.go)

# Function to run sweep for a tool
run_tool() {
    TOOL=$1
    CMD=$2
    echo "--- Benchmarking $TOOL ---"
    for WORKERS in 1 2 4 8 16; do
        echo "  Concurrency: $WORKERS"
        # Run command with concurrency params
        # Note: CMD should be a format string or function that accepts workers/queries
        # Simple substitution: run the command directly
        
        # Specific invocation logic per tool based on their CLI args
        if [ "$TOOL" == "rust" ]; then
            ./benchmarks/rust/rust_simple/target/release/rust_bench --data "$DATA" --workers $WORKERS --queries-per-worker $QUERIES --repeats $REPEATS --out-dir "$OUT_DIR"
        elif [ "$TOOL" == "go" ]; then
            ./benchmarks/go/go_bench --data "$DATA" --workers $WORKERS --queries-per-worker $QUERIES --repeats $REPEATS --out-dir "$OUT_DIR"
        elif [ "$TOOL" == "sqlite" ]; then
            uv run python3 benchmarks/sqlite/benchmark_sqlite.py --db "joined.db" --workers $WORKERS --queries-per-worker $QUERIES --repeats $REPEATS --out-dir "$OUT_DIR"
            # Note: SQLite needs joined.db. We need to ensure populate created it or we need to run create_sqlite_db.py first.
            # I will add sqlite creation to this script or pre-req.
        elif [ "$TOOL" == "postgres" ]; then
            uv run python3 benchmarks/postgres/benchmark_postgres.py --host localhost --db testdb --workers $WORKERS --queries-per-worker $QUERIES --repeats $REPEATS --out-dir "$OUT_DIR"
        elif [ "$TOOL" == "clickhouse" ]; then
            uv run python3 benchmarks/clickhouse/benchmark_clickhouse_flat.py --host localhost --port 8123 --workers $WORKERS --queries-per-worker $QUERIES --repeats $REPEATS --out-dir "$OUT_DIR"
        elif [ "$TOOL" == "python" ]; then
            uv run python3 benchmarks/python/benchmark_python_inmem.py --data "$DATA" --workers $WORKERS --queries-per-worker $QUERIES --repeats $REPEATS --out-dir "$OUT_DIR"
        elif [ "$TOOL" == "polars" ]; then
            uv run python3 benchmarks/polars/benchmark_polars.py --data "$DATA" --workers $WORKERS --queries-per-worker $QUERIES --repeats $REPEATS --out-dir "$OUT_DIR"
        fi
    done
}

# Pre-req: SQLite DB
if [ ! -f "joined.db" ]; then
    echo "Creating SQLite DB..."
    uv run python3 benchmarks/sqlite/create_sqlite_db.py --data "$DATA" --db "joined.db"
fi

# Run benchmarks
run_tool "rust"
run_tool "go"
run_tool "sqlite"
run_tool "postgres"
run_tool "clickhouse"
run_tool "python"
run_tool "polars"

echo "=== Sweep Completed ==="
