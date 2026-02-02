import sqlite3
import time
import random
import threading
import statistics
import argparse
import json
import os
import sys

# Use common helpers
here = os.path.abspath(os.path.dirname(__file__))
repo_root = os.path.abspath(os.path.join(here, '..', '..'))
if repo_root not in sys.path:
    sys.path.insert(0, repo_root)
from benchmarks.common.logging import write_jsonl
from benchmarks.common.mem import peak_rss_kb, now_ts


def worker_queries(db_file, qcount, sample_dnis, sample_rucs, sample_names):
    conn = sqlite3.connect(db_file)
    cur = conn.cursor()
    local_count = 0
    for j in range(qcount):
        dni = sample_dnis[j % len(sample_dnis)]
        cur.execute("SELECT COUNT(*) FROM joined_data WHERE documento = ?", (dni,))
        local_count += cur.fetchone()[0]

        if sample_rucs:
            ruc = sample_rucs[j % len(sample_rucs)]
            cur.execute("SELECT COUNT(*) FROM joined_data WHERE ruc = ?", (ruc,))
            local_count += cur.fetchone()[0]

        name = sample_names[j % len(sample_names)]
        cur.execute("SELECT COUNT(*) FROM joined_data WHERE nombres LIKE ? OR apellidos LIKE ?", (f'%{name}%', f'%{name}%'))
        local_count += cur.fetchone()[0]
    cur.close()
    conn.close()
    return local_count


def benchmark_sqlite(db_file, queries_per_worker=100, workers=1, repeats=1, seed=42, out_dir="bench_results/sqlite/smoke"):
    conn = sqlite3.connect(db_file, check_same_thread=False)
    cur = conn.cursor()
    # Configure WAL mode for better concurrent reads
    cur.execute("PRAGMA journal_mode=WAL;")
    cur.execute("PRAGMA synchronous=NORMAL;")
    conn.commit()
    cur.execute("SELECT COUNT(*) FROM joined_data")
    total = cur.fetchone()[0]
    print(f"SQLite DB has {total} records")

    sample_size = max(100, min(1000, queries_per_worker))
    cur.execute(f"SELECT documento FROM joined_data WHERE documento IS NOT NULL LIMIT {sample_size}")
    sample_dnis = [r[0] for r in cur.fetchall()]
    cur.execute(f"SELECT ruc FROM joined_data WHERE ruc IS NOT NULL LIMIT {sample_size}")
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
            local = worker_queries(db_file, qc, sample_dnis, sample_rucs, sample_names)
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
            'tool': 'sqlite', 'db_file': db_file, 'workers': workers, 'queries_per_worker': queries_per_worker,
            'repeat': rep, 'total_queries': total_queries, 'elapsed_seconds': elapsed, 'total_results': total_results,
            'peak_rss_kb': peak, 'timestamp': now_ts(), 'seed': seed
        }
        out_file = os.path.join(out_dir, f"sqlite_workers{workers}_qpw{queries_per_worker}_rep{rep}.jsonl")
        write_jsonl(out_file, out_obj)

        print(f"rep={rep} elapsed={elapsed:.4f}s total_results={total_results} peak_rss_kb={peak} (log: {out_file})")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="SQLite benchmark (standardized)")
    parser.add_argument("--db", default="joined.db")
    parser.add_argument("--queries-per-worker", type=int, default=100)
    parser.add_argument("--workers", type=int, default=1)
    parser.add_argument("--repeats", type=int, default=1)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--out-dir", default="bench_results/sqlite/smoke")
    args = parser.parse_args()

    benchmark_sqlite(args.db, args.queries_per_worker, args.workers, args.repeats, args.seed, args.out_dir)