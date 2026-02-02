#!/usr/bin/env bash
set -euo pipefail

if [ "$#" -lt 1 ]; then
    echo "Usage: $0 <data.csv> [queries_per_worker] [workers] [repeats]"
    exit 2
fi

DATA=${1}
QUERIES_PER_WORKER=${2:-100}
WORKERS=${3:-1}
REPEATS=${4:-1}

# Wrapper for Python-based Redis benchmark
python3 benchmark_redis.py --data "$DATA" --load --queries-per-worker $QUERIES_PER_WORKER --workers $WORKERS --repeats $REPEATS --out-dir "bench_results/redis/smoke"
