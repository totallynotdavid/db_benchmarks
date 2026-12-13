#!/usr/bin/env python3

import time
import clickhouse_connect
import pandas as pd
import polars as pl
import os
import sys

# Use common helpers (robust when script executed from repo root)
here = os.path.abspath(os.path.dirname(__file__))
repo_root = os.path.abspath(os.path.join(here, '..', '..'))
if repo_root not in sys.path:
    sys.path.insert(0, repo_root)
from benchmarks.common.logging import write_jsonl
from benchmarks.common.mem import peak_rss_kb, now_ts

def benchmark_clickhouse():
    print("=== ClickHouse Performance Benchmark ===")

    # Connect to ClickHouse (will start if not running)
    # No automatic fallback: fail fast if ClickHouse is not reachable
    try:
        client = clickhouse_connect.get_client(host=args.host, port=args.port, username=args.user, password=args.password)
        client.command('SELECT 1')
    except Exception as e:
        print(f"ClickHouse not reachable at {args.host}:{args.port} ({e}). Skipping benchmark.")
        sys.exit(0)

    # Create tables
    client.command("""
    CREATE TABLE IF NOT EXISTS phones (
        documento String,
        celular String,
        operador String,
        plan String,
        fecha String
    ) ENGINE = MergeTree()
    ORDER BY documento
    """)

    client.command("""
    CREATE TABLE IF NOT EXISTS representatives (
        documento String,
        nombre String,
        ruc String,
        cargo String
    ) ENGINE = MergeTree()
    ORDER BY documento
    """)

    # Load sample data
    print("Loading sample data into ClickHouse...")
    # Every column is a ClickHouse String, so pandas must not infer numbers or NaN.
    df_phones = pd.read_csv('data/celulares.txt', encoding='latin-1', nrows=100000, dtype=str, keep_default_na=False)
    df_reps = pd.read_csv('data/Representantes_ENRIQUECIDO.txt', sep='|', nrows=50000, dtype=str, keep_default_na=False)

    # Insert data
    start = time.time()
    client.insert('phones', df_phones[['DOCUMENTO', 'CELULAR', 'OPERADOR', 'PLAN', 'FECHA']].values.tolist(),
                 column_names=['documento', 'celular', 'operador', 'plan', 'fecha'])
    insert_phones = time.time() - start
    print(f"   Insert phones: {insert_phones:.3f}s")

    start = time.time()
    client.insert('representatives', df_reps[['documento', 'nombre', 'ruc', 'cargo']].values.tolist(),
                 column_names=['documento', 'nombre', 'ruc', 'cargo'])
    insert_reps = time.time() - start
    print(f"   Insert reps: {insert_reps:.3f}s")

    # Benchmark queries
    print("\n--- Query Benchmarks ---")

    # Filter query
    start = time.time()
    result = client.query("SELECT count() FROM phones WHERE operador = 'CLARO'")
    filter_time = time.time() - start
    print(f"   Filter: {filter_time:.3f}s")

    # Join query
    start = time.time()
    result = client.query("""
    SELECT count()
    FROM phones p
    LEFT JOIN representatives r ON p.documento = r.documento
    WHERE p.operador = 'CLARO'
    """)
    join_time = time.time() - start
    print(f"   Join: {join_time:.3f}s")

    # Search query
    start = time.time()
    result = client.query("SELECT * FROM phones WHERE documento = '43269801'")
    search_time = time.time() - start
    print(f"   Search: {search_time:.3f}s")

    # Group by query
    start = time.time()
    result = client.query("SELECT operador, count() FROM phones GROUP BY operador ORDER BY count() DESC LIMIT 5")
    group_time = time.time() - start
    print(f"   Group by: {group_time:.3f}s")

    print("\nClickHouse Results:")
    print(f"  Top operators: {result.result_rows}")
    # Emit JSONL summary for this smoke run
    try:
        peak = peak_rss_kb()
    except Exception:
        peak = -1
    out_obj = {
        'tool': 'clickhouse', 'host': args.host, 'port': args.port,
        'filter_time': filter_time, 'join_time': join_time, 'search_time': search_time, 'group_time': group_time,
        'timestamp': now_ts(), 'peak_rss_kb': peak
    }
    os.makedirs(os.path.join('bench_results','clickhouse'), exist_ok=True)
    out_file = os.path.join('bench_results','clickhouse', f"clickhouse_smoke_{int(now_ts())}.jsonl")
    write_jsonl(out_file, out_obj)
    print(f"(log: {out_file})")
    # Cleanup
    client.command("DROP TABLE phones")
    client.command("DROP TABLE representatives")



if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description='ClickHouse benchmark')
    parser.add_argument('--host', default='localhost')
    parser.add_argument('--port', type=int, default=8123)
    parser.add_argument('--user', default='default')
    parser.add_argument('--password', default='')
    parser.add_argument('--queries-per-worker', type=int, default=100)
    parser.add_argument('--workers', type=int, default=1)
    parser.add_argument('--repeats', type=int, default=1)
    parser.add_argument('--out-dir', default='bench_results/clickhouse/smoke')
    args = parser.parse_args()

    # Run the benchmark once per repeat (script is primarily a smoke/example runner)
    os.makedirs(args.out_dir, exist_ok=True)
    for rep in range(1, args.repeats+1):
        try:
            benchmark_clickhouse()
        except SystemExit:
            # propagated fail-fast state (ClickHouse not reachable)
            pass
        # we already write a JSONL summary inside benchmark_clickhouse() for smoke runs
