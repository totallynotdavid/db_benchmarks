import csv
import time
import threading
import psutil
import os
import resource
import json
import random

import sys
# Use common helpers
here = os.path.abspath(os.path.dirname(__file__))
repo_root = os.path.abspath(os.path.join(here, '..', '..'))
if repo_root not in sys.path:
    sys.path.insert(0, repo_root)
from benchmarks.common.logging import write_jsonl
from benchmarks.common.mem import peak_rss_kb, now_ts


def get_memory_usage():
    # Keep the convenience function but prefer peak_rss_kb for final reporting
    try:
        import psutil
        process = psutil.Process(os.getpid())
        return process.memory_info().rss / 1024 / 1024  # MB
    except Exception:
        return -1

def load_data(filename):
    records = []
    with open(filename, 'r', encoding='utf-8') as f:
        reader = csv.reader(f)
        next(reader)  # skip header
        for row in reader:
            records.append({
                'documento': row[0],
                'razon_social': row[1],
                'nombres': row[2],
                'apellidos': row[3],
                'ruc': row[4],
                'razon_excel': row[5],
                'nombres_excel': row[6],
                'apellidos_excel': row[7],
                'phones': row[8],
            })
    return records

def build_indexes(records):
    dni_index = {}
    ruc_index = {}
    name_index = {}

    for i, rec in enumerate(records):
        # DNI
        dni = rec['documento']
        if dni not in dni_index:
            dni_index[dni] = []
        dni_index[dni].append(i)

        # RUC
        ruc = rec['ruc']
        if ruc:
            if ruc not in ruc_index:
                ruc_index[ruc] = []
            ruc_index[ruc].append(i)

        # Names
        name_str = f"{rec['nombres']} {rec['apellidos']} {rec['nombres_excel']} {rec['apellidos_excel']}".lower()
        for token in name_str.split():
            if token not in name_index:
                name_index[token] = []
            name_index[token].append(i)

    return dni_index, ruc_index, name_index

def search_dni(index, query):
    return len(index.get(query, []))

def search_ruc(index, query):
    return len(index.get(query, []))

def search_name(index, query):
    query_lower = query.lower()
    matched = set()
    for token in query_lower.split():
        for row in index.get(token, []):
            matched.add(row)
    return len(matched)

def benchmark(dni_index, ruc_index, name_index, num_queries, concurrent):
    sample_dnis = ["43269801", "10441792498", "72815547"]
    sample_rucs = ["20100012345", "20512345678"]
    sample_names = ["MARIA", "PEREZ", "GARCIA"]

    start = time.time()

    if concurrent:
        threads = []
        for i in range(10):
            t = threading.Thread(target=lambda: run_queries(dni_index, ruc_index, name_index, num_queries//10, sample_dnis, sample_rucs, sample_names))
            threads.append(t)
            t.start()
        for t in threads:
            t.join()
    else:
        run_queries(dni_index, ruc_index, name_index, num_queries, sample_dnis, sample_rucs, sample_names)

    elapsed = time.time() - start
    print(f"Processed {num_queries * 3} queries in {elapsed:.4f}s")

def run_queries(dni_index, ruc_index, name_index, num, dnis, rucs, names):
    for j in range(num):
        dni = dnis[j % len(dnis)]
        search_dni(dni_index, dni)

        ruc = rucs[j % len(rucs)]
        search_ruc(ruc_index, ruc)

        name = names[j % len(names)]
        search_name(name_index, name)

if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description="Python in-memory benchmark (standardized)")
    parser.add_argument("--data", default="$HOME/bench_data/joined_full.csv", help="Path to joined CSV file")
    parser.add_argument("--queries-per-worker", type=int, default=100, help="Queries per worker")
    parser.add_argument("--workers", type=int, default=1, help="Number of worker threads")
    parser.add_argument("--repeats", type=int, default=1, help="Repeats per configuration")
    parser.add_argument("--seed", type=int, default=42, help="Random seed")
    parser.add_argument("--out-dir", default="bench_results/python_inmem/smoke", help="Output directory for runs")
    args = parser.parse_args()

    # Load and build
    data_path = os.path.expanduser(args.data)
    print(f"Loading data from {data_path}...")
    records = load_data(data_path)
    print(f"Loaded {len(records)} records")

    print("Building indexes...")
    dni_index, ruc_index, name_index = build_indexes(records)

    # Run standardized benchmark
    def run_benchmark_with_args(records, queries_per_worker, workers, repeats, seed, data_path, out_dir):
        import random
        random.seed(seed)

        # Sample keys from records
        documentos = list({r['documento'] for r in records if r['documento']})
        rucs = list({r['ruc'] for r in records if r['ruc']})

        # Gather name tokens
        name_tokens = set()
        for r in records:
            s = f"{r['nombres']} {r['apellidos']} {r['nombres_excel']} {r['apellidos_excel']}".lower()
            for t in s.split():
                name_tokens.add(t)
        name_tokens = [t for t in name_tokens if t]

        # Choose samples
        sample_size = max(50, min(1000, queries_per_worker))
        sample_dnis = random.sample(documentos, min(len(documentos), sample_size))
        sample_rucs = random.sample(rucs, min(len(rucs), sample_size)) if rucs else []
        sample_names = random.sample(name_tokens, min(len(name_tokens), sample_size))

        os.makedirs(out_dir, exist_ok=True)

        for rep in range(1, repeats + 1):
            total_queries = workers * queries_per_worker
            per_worker = [total_queries // workers + (1 if i < (total_queries % workers) else 0) for i in range(workers)]

            start_time = time.time()
            total_results = 0

            # Run concurrent workers
            threads = []
            results_lock = threading.Lock()

            def worker_fn(qcount):
                local_count = 0
                for j in range(qcount):
                    dni = sample_dnis[j % len(sample_dnis)]
                    local_count += search_dni(dni_index, dni)

                    if sample_rucs:
                        ruc = sample_rucs[j % len(sample_rucs)]
                        local_count += search_ruc(ruc_index, ruc)

                    name = sample_names[j % len(sample_names)]
                    local_count += search_name(name_index, name)
                with results_lock:
                    nonlocal total_results
                    total_results += local_count

            for q in per_worker:
                t = threading.Thread(target=worker_fn, args=(q,))
                threads.append(t)
                t.start()
            for t in threads:
                t.join()

            elapsed = time.time() - start_time
            peak = peak_rss_kb()

            # Write JSONL
            out_obj = {
                'tool': 'python_inmem', 'data': data_path, 'workers': workers, 'queries_per_worker': queries_per_worker,
                'repeat': rep, 'total_queries': total_queries, 'elapsed_seconds': elapsed, 'total_results': total_results,
                'peak_rss_kb': peak, 'timestamp': now_ts(), 'seed': seed
            }
            out_file = os.path.join(out_dir, f"python_inmem_workers{workers}_qpw{queries_per_worker}_rep{rep}.jsonl")
            write_jsonl(out_file, out_obj)

            print(f"rep={rep} elapsed={elapsed:.4f}s total_results={total_results} peak_rss_kb={peak} (log: {out_file})")

    run_benchmark_with_args(records, args.queries_per_worker, args.workers, args.repeats, args.seed, data_path, args.out_dir)