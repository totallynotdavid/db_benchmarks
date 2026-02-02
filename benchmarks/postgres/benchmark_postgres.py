#!/usr/bin/env python3
"""
PostgreSQL Benchmark - 300 operations on joined data
"""

import time
import argparse
import json
import os
import random
import threading
import sys
import psycopg2
import psycopg2.pool
from psycopg2 import sql

# Use common helpers
here = os.path.abspath(os.path.dirname(__file__))
repo_root = os.path.abspath(os.path.join(here, '..', '..'))
if repo_root not in sys.path:
    sys.path.insert(0, repo_root)
from benchmarks.common.logging import write_jsonl
from benchmarks.common.mem import peak_rss_kb, now_ts


_prepared_conns = set()

def worker_queries_from_pool(pool, qcount, sample_dnis, sample_rucs, sample_names):
    conn = pool.getconn()
    try:
        cur = conn.cursor()
        # Prepare statements once per connection for faster repeated execution
        cid = id(conn)
        if cid not in _prepared_conns:
            try:
                cur.execute("PREPARE stmt_dni (text) AS SELECT COUNT(*) FROM joined_data WHERE documento = $1")
                cur.execute("PREPARE stmt_ruc (text) AS SELECT COUNT(*) FROM joined_data WHERE ruc = $1")
                cur.execute("PREPARE stmt_name (text) AS SELECT COUNT(*) FROM joined_data WHERE nombres ILIKE $1 OR apellidos ILIKE $1")
                _prepared_conns.add(cid)
            except Exception:
                # If PREPARE is not supported or fails, fall back to normal queries
                pass

        local_count = 0
        for j in range(qcount):
            dni = sample_dnis[j % len(sample_dnis)]
            try:
                cur.execute("EXECUTE stmt_dni(%s)", (dni,))
            except Exception:
                cur.execute("SELECT COUNT(*) FROM joined_data WHERE documento = %s", (dni,))
            local_count += cur.fetchone()[0]

            if sample_rucs:
                ruc = sample_rucs[j % len(sample_rucs)]
                try:
                    cur.execute("EXECUTE stmt_ruc(%s)", (ruc,))
                except Exception:
                    cur.execute("SELECT COUNT(*) FROM joined_data WHERE ruc = %s", (ruc,))
                local_count += cur.fetchone()[0]

            name = sample_names[j % len(sample_names)]
            pattern = f"%{name}%"
            try:
                cur.execute("EXECUTE stmt_name(%s)", (pattern,))
            except Exception:
                cur.execute("SELECT COUNT(*) FROM joined_data WHERE nombres ILIKE %s OR apellidos ILIKE %s", (pattern, pattern))
            local_count += cur.fetchone()[0]
        cur.close()
    finally:
        pool.putconn(conn)
    return local_count


def benchmark_postgresql(host, dbname, user, password, port, queries_per_worker, workers, repeats, seed, out_dir):
    db_cfg = {'dbname': dbname, 'user': user, 'password': password, 'host': host, 'port': port}

    # Ensure deterministic sampling
    random.seed(seed)

    # get samples from DB
    try:
        conn = psycopg2.connect(**db_cfg)
    except psycopg2.OperationalError as e:
        print(f"Postgres not reachable at {host}:{port} ({e}). Skipping benchmark.")
        return
    cur = conn.cursor()
    cur.execute("SELECT COUNT(*) FROM joined_data")
    total = cur.fetchone()[0]
    print(f"Database has {total} records")

    sample_size = max(100, min(1000, queries_per_worker))
    cur.execute(f"SELECT documento FROM joined_data WHERE documento IS NOT NULL ORDER BY random() LIMIT {sample_size}")
    sample_dnis = [r[0] for r in cur.fetchall()]
    cur.execute(f"SELECT ruc FROM joined_data WHERE ruc IS NOT NULL ORDER BY random() LIMIT {sample_size}")
    sample_rucs = [r[0] for r in cur.fetchall()]
    cur.execute(f"SELECT nombres, apellidos FROM joined_data LIMIT {sample_size*5}")
    name_tokens = set()
    for a,b in cur.fetchall():
        for part in (a or '', b or ''):
            for t in str(part).lower().split():
                name_tokens.add(t)
    sample_names = random.sample(list(name_tokens), min(len(name_tokens), sample_size))
    cur.close()
    conn.close()

    os.makedirs(out_dir, exist_ok=True)

    # Initialize connection pool
    pool = psycopg2.pool.SimpleConnectionPool(minconn=1, maxconn=max(2, workers), **db_cfg)

    random.seed(seed)
    for rep in range(1, repeats+1):
        total_queries = queries_per_worker * workers
        base = total_queries // workers
        extras = total_queries % workers

        start = time.time()
        threads = []
        results = []
        lock = threading.Lock()

        def thread_fn(qc):
            local = worker_queries_from_pool(pool, qc, sample_dnis, sample_rucs, sample_names)
            with lock:
                results.append(local)

        for i in range(workers):
            qc = base + (1 if i < extras else 0)
            t = threading.Thread(target=thread_fn, args=(qc,))
            threads.append(t)
            t.start()
        for t in threads:
            t.join()

        elapsed = time.time() - start
        total_results = sum(results)
        peak = peak_rss_kb()

        out_obj = {
            'tool': 'postgres', 'host': host, 'db': dbname, 'workers': workers, 'queries_per_worker': queries_per_worker,
            'repeat': rep, 'total_queries': total_queries, 'elapsed_seconds': elapsed, 'total_results': total_results,
            'peak_rss_kb': peak, 'timestamp': now_ts(), 'seed': seed
        }
        out_file = os.path.join(out_dir, f"postgres_workers{workers}_qpw{queries_per_worker}_rep{rep}.jsonl")
        write_jsonl(out_file, out_obj)

        print(f"rep={rep} elapsed={elapsed:.4f}s total_results={total_results} peak_rss_kb={peak} (log: {out_file})")

    # Close pool
    pool.closeall()

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Postgres benchmark (standardized)")
    parser.add_argument("--host", default="localhost")
    parser.add_argument("--port", default="5432")
    parser.add_argument("--db", default="testdb")
    parser.add_argument("--user", default="postgres")
    parser.add_argument("--password", default="postgres")
    parser.add_argument("--queries-per-worker", type=int, default=100)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--repeats", type=int, default=1)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--out-dir", default="bench_results/postgres/smoke")
    args = parser.parse_args()

    benchmark_postgresql(args.host, args.db, args.user, args.password, args.port, args.queries_per_worker, args.workers, args.repeats, args.seed, args.out_dir)