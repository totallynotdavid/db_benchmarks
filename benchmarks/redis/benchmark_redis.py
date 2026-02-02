#!/usr/bin/env python3
"""Redis benchmark: bulk loader + concurrent runner with JSONL output

Usage examples:
  # Load full CSV into Redis (pipelines) and run a small smoke
  python3 benchmark_redis.py --data /home/dubu/bench_data/joined_full.csv --load --queries-per-worker 100 --workers 10 --repeats 1 --out-dir bench_results/redis/smoke

Notes:
- Requires redis server reachable and `redis` Python package installed (redis-py).
- This script fails fast if Redis is not reachable.
"""

import argparse
import csv
import os
import time
import json
import random
from concurrent.futures import ThreadPoolExecutor
import redis
import sys

# Use common helpers
here = os.path.abspath(os.path.dirname(__file__))
repo_root = os.path.abspath(os.path.join(here, '..', '..'))
if repo_root not in sys.path:
    sys.path.insert(0, repo_root)
from benchmarks.common.logging import write_jsonl
from benchmarks.common.mem import peak_rss_kb, now_ts


def preflight_redis(host, port):
    try:
        r = redis.Redis(host=host, port=port, decode_responses=True)
        r.ping()
    except Exception as e:
        raise RuntimeError(f"Redis not reachable at {host}:{port}: {e}")


def bulk_load(r, data_path, batch_size=1000):
    # Load CSV and use pipeline for efficient writes
    written = 0
    with open(data_path, 'r', encoding='utf-8') as f:
        reader = csv.reader(f)
        header = next(reader)
        pipe = r.pipeline()
        for i, row in enumerate(reader, start=1):
            # expected columns: documento, razon_social, nombres, apellidos, ruc, razon_excel, nombres_excel, apellidos_excel, phones
            doc = row[0]
            noms = row[2]
            apells = row[3]
            ruc = row[4]
            phones = row[8] if len(row) > 8 else ''
            if not doc:
                continue
            # HSET for doc
            pipe.hset(f"doc:{doc}", mapping={"ruc": ruc, "nombres": noms, "apellidos": apells, "phones": phones})
            if ruc:
                pipe.hset(f"ruc:{ruc}", mapping={"documento": doc, "nombres": noms, "apellidos": apells, "phones": phones})
            # Name tokens
            for token in (noms or '').split() + (apells or '').split():
                if token:
                    pipe.sadd(f"name:{token}", doc)
            if i % batch_size == 0:
                pipe.execute()
                pipe = r.pipeline()
        # finalize
        try:
            pipe.execute()
        except Exception:
            pass
    return written


def worker_run(r_conf, qcount, sample_dnis, sample_rucs, sample_names, seed):
    r = redis.Redis(**r_conf, decode_responses=True)
    local_total = 0
    rnd = random.Random(seed)
    for j in range(qcount):
        dni = rnd.choice(sample_dnis)
        if r.exists(f"doc:{dni}"):
            local_total += 1
        if sample_rucs:
            ruc = rnd.choice(sample_rucs)
            if r.exists(f"ruc:{ruc}"):
                local_total += 1
        name = rnd.choice(sample_names)
        # use SCARD for name set size
        name_count = r.scard(f"name:{name}")
        local_total += int(name_count)
    return local_total


def benchmark_redis(data, host, port, load, queries_per_worker, workers, repeats, seed, out_dir):
    r_conf = {"host": host, "port": port}
    preflight_redis(host, port)

    if load:
        print(f"Loading data from {data} into Redis {host}:{port}...")
        bulk_load(redis.Redis(**r_conf, decode_responses=True), data)
        print("Load complete")

    # prepare samples
    r = redis.Redis(**r_conf, decode_responses=True)
    # sample keys from Redis to avoid scanning entire dataset in Python
    sample_dnis = []
    sample_rucs = []
    sample_names = []
    # We'll gather samples by scanning a small portion of the keyspace
    cur = 0
    for _ in range(1000):
        cur, keys = r.scan(cur, match='doc:*', count=1000)
        for k in keys:
            sample_dnis.append(k.split(':', 1)[1])
        if cur == 0:
            break
    cur = 0
    for _ in range(1000):
        cur, keys = r.scan(cur, match='ruc:*', count=1000)
        for k in keys:
            sample_rucs.append(k.split(':', 1)[1])
        if cur == 0:
            break
    cur = 0
    for _ in range(1000):
        cur, keys = r.scan(cur, match='name:*', count=1000)
        for k in keys:
            sample_names.append(k.split(':', 1)[1])
        if cur == 0:
            break

    # fallback if sampling empty (should not happen if data loaded)
    if not sample_dnis:
        raise RuntimeError("No doc:* keys found in Redis; ensure data is loaded")
    if not sample_names:
        raise RuntimeError("No name:* keys found in Redis; ensure data is loaded")

    os.makedirs(out_dir, exist_ok=True)
    random.seed(seed)

    for rep in range(1, repeats + 1):
        total_queries = queries_per_worker * workers
        per_worker = [total_queries // workers + (1 if i < (total_queries % workers) else 0) for i in range(workers)]
        start = time.time()
        with ThreadPoolExecutor(max_workers=workers) as ex:
            futures = [ex.submit(worker_run, r_conf, q, sample_dnis, sample_rucs, sample_names, seed + i) for i, q in enumerate(per_worker)]
            total_results = sum(f.result() for f in futures)
        elapsed = time.time() - start
        peak = peak_rss_kb()

        out_obj = {
            'tool': 'redis', 'host': host, 'port': port, 'workers': workers, 'queries_per_worker': queries_per_worker,
            'repeat': rep, 'total_queries': total_queries, 'elapsed_seconds': elapsed, 'total_results': total_results,
            'peak_rss_kb': peak, 'timestamp': now_ts(), 'seed': seed
        }
        out_file = os.path.join(out_dir, f"redis_workers{workers}_qpw{queries_per_worker}_rep{rep}.jsonl")
        write_jsonl(out_file, out_obj)

        print(f"rep={rep} elapsed={elapsed:.4f}s total_results={total_results} peak_rss_kb={peak} (log: {out_file})")


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Redis benchmark (load + concurrent run)')
    parser.add_argument('--data', required=True)
    parser.add_argument('--host', default='localhost')
    parser.add_argument('--port', type=int, default=6379)
    parser.add_argument('--load', action='store_true', help='Load the CSV into Redis before running')
    parser.add_argument('--queries-per-worker', type=int, default=100)
    parser.add_argument('--workers', type=int, default=1)
    parser.add_argument('--repeats', type=int, default=1)
    parser.add_argument('--seed', type=int, default=42)
    parser.add_argument('--out-dir', default='bench_results/redis/smoke')
    args = parser.parse_args()

    benchmark_redis(args.data, args.host, args.port, args.load, args.queries_per_worker, args.workers, args.repeats, args.seed, args.out_dir)
