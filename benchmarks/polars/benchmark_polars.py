import polars as pl
import time
import argparse
import sys
import os
import random

# Common helpers
here = os.path.abspath(os.path.dirname(__file__))
repo_root = os.path.abspath(os.path.join(here, '..', '..'))
if repo_root not in sys.path:
    sys.path.insert(0, repo_root)

# Try import logging, else stub
try:
    from benchmarks.common.logging import write_jsonl
    from benchmarks.common.mem import peak_rss_kb, now_ts
except ImportError:
    def write_jsonl(path, data):
        import json
        with open(path, 'a') as f:
            f.write(json.dumps(data) + '\n')
    def peak_rss_kb():
        return 0
    def now_ts():
        return time.time()

def benchmark_polars(data_path, queries_per_worker, workers, repeats, out_dir):
    print(f"=== POLARS BENCHMARK (Queries: {queries_per_worker}, Workers: {workers}) ===")
    print(f"Loading {data_path}...")
    
    start_load = time.time()
    # Lazy or Eager? Benchmark usually tests loaded memory performance, so eager load first.
    # Note: re-chunks might happen.
    # Enforce string types for IDs to avoid type mismatch in filters
    df = pl.read_csv(data_path, schema_overrides={'documento': pl.Utf8, 'ruc': pl.Utf8, 'phones': pl.Utf8}, ignore_errors=True)
    # OPTIMIZATION: Sort by 'documento' to enable binary search on filter
    df = df.sort("documento").with_columns(pl.col("documento").set_sorted())
    print(f"Loaded and sorted {len(df)} records in {time.time() - start_load:.2f}s")
    
    # Prepare samples
    sample_size = max(100, min(1000, queries_per_worker))
    
    # Random sampling from DF
    shuffled = df.sample(n=sample_size, with_replacement=True, seed=42)
    sample_dnis = shuffled['documento'].cast(pl.Utf8).to_list()
    # sample_rucs if exists
    if 'ruc' in df.columns:
        sample_rucs = df.sample(n=sample_size, with_replacement=True, seed=42)['ruc'].cast(pl.Utf8).to_list()
    else:
        sample_rucs = []

    # Names for fuzzy
    sample_names = ["JUAN", "MARIA", "CARLOS", "LUIS", "ANA", "ROSA", "ALBERTO", "JORGE"]

    os.makedirs(out_dir, exist_ok=True)
    
    # Polars is multi-threaded by default for analytic queries. 
    # But here we are simulating "concurrent requests" (QPS). 
    # Using Python threads with Polars is tricky due to GIL, but Polars releases GIL.
    # However, for "search" (filter), Polars is super fast.
    
    import threading
    
    for rep in range(1, repeats+1):
        print(f"Run {rep}/{repeats}...")
        
        results = []
        lock = threading.Lock()
        
        def worker_fn(q_count):
            local_count = 0
            for i in range(q_count):
                # Query 1: Exact Match Documento
                dni = sample_dnis[i % len(sample_dnis)]
                # Filter
                # cnt = df.filter(pl.col("documento") == dni).height
                # Optimized count
                cnt = df.filter(pl.col("documento") == dni).select(pl.len()).item()
                local_count += cnt
                
                # Query 2: Exact Match RUC
                if sample_rucs:
                    ruc = sample_rucs[i % len(sample_rucs)]
                    if ruc is None:
                         cnt = df.filter(pl.col("ruc").is_null()).select(pl.len()).item()
                    else:
                         cnt = df.filter(pl.col("ruc") == ruc).select(pl.len()).item()
                    local_count += cnt
                
                # Query 3: Fuzzy Name (Contains)
                name = sample_names[i % len(sample_names)]
                # .str.contains is regex by default? no, literal=True in newer polars, or escape.
                # assuming standard contains
                cnt = df.filter(
                    pl.col("nombres").str.contains(name, literal=True) | 
                    pl.col("apellidos").str.contains(name, literal=True)
                ).select(pl.len()).item()
                local_count += cnt
            
            with lock:
                results.append(local_count)

        start = time.time()
        threads = []
        total_queries = queries_per_worker * workers
        base = total_queries // workers
        
        for i in range(workers):
            t = threading.Thread(target=worker_fn, args=(base,))
            threads.append(t)
            t.start()
            
        for t in threads:
            t.join()
            
        elapsed = time.time() - start
        total_hits = sum(results)
        peak = peak_rss_kb()
        
        out_obj = {
            'tool': 'polars', 'data': data_path,
            'workers': workers, 'queries_per_worker': queries_per_worker,
            'repeat': rep, 'elapsed_seconds': elapsed, 'total_results': total_hits,
            'peak_rss_kb': peak, 'timestamp': now_ts()
        }
        out_file = os.path.join(out_dir, f"polars_workers{workers}_queries{queries_per_worker}_run{rep}.jsonl")
        write_jsonl(out_file, out_obj)
        print(f"  Done in {elapsed:.4f}s")

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument('--data', required=True)
    parser.add_argument('--queries-per-worker', type=int, default=100)
    parser.add_argument('--workers', type=int, default=1)
    parser.add_argument('--repeats', type=int, default=1)
    parser.add_argument('--out-dir', default='bench_results/polars')
    args = parser.parse_args()
    
    benchmark_polars(args.data, args.queries_per_worker, args.workers, args.repeats, args.out_dir)