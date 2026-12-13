#!/usr/bin/env python3
import time
import clickhouse_connect
import argparse
import sys
import os
import random

# Common helpers
here = os.path.abspath(os.path.dirname(__file__))
repo_root = os.path.abspath(os.path.join(here, '..', '..'))
if repo_root not in sys.path:
    sys.path.insert(0, repo_root)
from benchmarks.common.logging import write_jsonl
from benchmarks.common.mem import peak_rss_kb, now_ts

# Reuse Postgres query logic essentially: point lookups and aggregations
# Postgres does:
# 1. 1000 loops of: 
#    - count where doc = X
#    - count where ruc = Y
#    - count where name ilike Z
#
# We should do the same for apples-to-apples.

def benchmark_clickhouse(host, port, user, password, queries_per_worker, workers, repeats, out_dir):
    try:
        # The worker threads share this client, and a ClickHouse session runs one query at a time.
        client = clickhouse_connect.get_client(host=host, port=port, username=user, password=password, autogenerate_session_id=False)
        client.command('SELECT 1')
    except Exception as e:
        print(f"ClickHouse unreachable: {e}")
        return

    # Warmup / Get samples
    print("Getting samples...")
    # Get random docs
    sample_size = max(100, min(1000, queries_per_worker))
    
    # ClickHouse 'ORDER BY rand()' is slow on large datasets if not careful, but okay for 2.4M.
    docs = client.query(f"SELECT documento FROM joined_data WHERE documento != '' ORDER BY rand() LIMIT {sample_size}").result_rows
    sample_dnis = [r[0] for r in docs]
    
    rucs = client.query(f"SELECT ruc FROM joined_data WHERE ruc != '' ORDER BY rand() LIMIT {sample_size}").result_rows
    sample_rucs = [r[0] for r in rucs]
    
    # Names are harder to sample randomly efficiently without scanning, assume we take from top or random
    names = client.query(f"SELECT nombres FROM joined_data LIMIT {sample_size*5}").result_rows
    name_tokens = set()
    for row in names:
        val = row[0]
        for t in val.lower().split():
            if len(t) > 3: name_tokens.add(t)
    sample_names = random.sample(list(name_tokens), min(len(name_tokens), sample_size))

    os.makedirs(out_dir, exist_ok=True)

    import threading
    
    for rep in range(1, repeats+1):
        print(f"Run {rep}/{repeats}...")
        
        # Thread function
        results = []
        lock = threading.Lock()
        
        def worker_fn(q_count, worker_id):
            local_count = 0
            # Reuse client? ClickHouse HTTP client is thread safe usually, but better new client per thread?
            # clickhouse_connect client is thread safe.
            
            for i in range(q_count):
                # Query 1: Doc
                dni = sample_dnis[i % len(sample_dnis)]
                # Using simple f-string for query, parameterization in clickhouse_connect exists but simple is fine for bench
                # parameters={'p': dni}
                res = client.command('SELECT count() FROM joined_data WHERE documento = {p:String}', parameters={'p': dni})
                local_count += res
                
                # Query 2: RUC
                if sample_rucs:
                    ruc = sample_rucs[i % len(sample_rucs)]
                    res = client.command('SELECT count() FROM joined_data WHERE ruc = {p:String}', parameters={'p': ruc})
                    local_count += res
                
                # Query 3: Fuzzy Name
                name = sample_names[i % len(sample_names)]
                # ILIKE equivalent via positionCaseInsensitive or ilike
                # pattern = f'%{name}%'
                # res = client.command('SELECT count() FROM joined_data WHERE ilike(nombres, {p:String}) OR ilike(apellidos, {p:String})', parameters={'p': pattern})
                # Optimization: ClickHouse has specific functions. Let's stick to standard SQL standard ilike if enabled or generic
                # Actually, strictly standard SQL:
                pattern = f'%{name}%'
                res = client.command("SELECT count() FROM joined_data WHERE ilike(nombres, {p:String}) OR ilike(apellidos, {p:String})", parameters={'p': pattern})
                local_count += res

            with lock:
                results.append(local_count)

        start = time.time()
        threads = []
        base = (queries_per_worker * workers) // workers
        
        for i in range(workers):
            t = threading.Thread(target=worker_fn, args=(base, i))
            threads.append(t)
            t.start()
        
        for t in threads:
            t.join()
            
        elapsed = time.time() - start
        total_hits = sum(results)
        peak = peak_rss_kb()
        
        out_obj = {
            'tool': 'clickhouse', 'host': host, 'port': port,
            'workers': workers, 'queries_per_worker': queries_per_worker,
            'repeat': rep, 'elapsed_seconds': elapsed, 'total_results': total_hits,
            'peak_rss_kb': peak, 'timestamp': now_ts()
        }
        out_file = os.path.join(out_dir, f"clickhouse_workers{workers}_queries{queries_per_worker}_run{rep}.jsonl")
        write_jsonl(out_file, out_obj)
        print(f"  Done in {elapsed:.4f}s")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument('--host', default='localhost')
    parser.add_argument('--port', default=8123, type=int)
    parser.add_argument('--user', default='default')
    parser.add_argument('--password', default='')
    parser.add_argument('--workers', type=int, default=1)
    parser.add_argument('--queries-per-worker', type=int, default=1000)
    parser.add_argument('--repeats', type=int, default=1)
    parser.add_argument('--out-dir', default='bench_results/clickhouse')
    args = parser.parse_args()
    
    benchmark_clickhouse(args.host, args.port, args.user, args.password, args.queries_per_worker, args.workers, args.repeats, args.out_dir)
