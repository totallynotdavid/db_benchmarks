#!/usr/bin/env python3
import glob
import json
import csv
import sys
import os

OUT_DIR = "bench_results/sweep"
CSV_FILE = "benchmark_summary.csv"

def main():
    if len(sys.argv) > 1:
        out_dir = sys.argv[1]
    else:
        out_dir = OUT_DIR

    print(f"Scanning {out_dir}...")
    files = glob.glob(os.path.join(out_dir, "**/*.jsonl"), recursive=True) + glob.glob(os.path.join(out_dir, "**/*.json"), recursive=True)
    
    records = []
    
    for fpath in files:
        try:
            with open(fpath, 'r') as f:
                # JSONL might have multiple lines, JSON might be single object
                if fpath.endswith('.jsonl'):
                    for line in f:
                        if line.strip():
                            records.append(json.loads(line))
                else:
                    records.append(json.load(f))
        except Exception as e:
            print(f"Error reading {fpath}: {e}")

    if not records:
        print("No records found.")
        return

    # Normalize fields
    # Expected: tool, workers, queries_per_worker, repeat, elapsed_seconds, total_results, peak_rss_kb
    normalized = []
    for r in records:
        # Rust uses 'elapsed_seconds' but snake case.
        # Python/Polars use 'elapsed'.
        # Go uses ...
        
        tool = r.get('tool', 'unknown')
        workers = r.get('workers', 1)
        queries = r.get('queries', r.get('queries_per_worker', 0)) * workers
        # queries_per_worker might be missing in some
        
        elapsed = r.get('elapsed_seconds', r.get('elapsed', 0))
        total_res = r.get('total_results', 0)
        rss = r.get('peak_rss_kb', 0)
        
        # Calculate QPS
        qps = total_res / elapsed if elapsed > 0 else 0
        
        normalized.append({
            'Tool': tool,
            'Concurrency': workers,
            'Queries': queries,
            'Repeat': r.get('repeat', r.get('run', 0)),
            'Elapsed (s)': f"{elapsed:.4f}",
            'QPS': f"{qps:.2f}",
            'RSS (KB)': rss
        })

    # Sort
    normalized.sort(key=lambda x: (x['Tool'], int(x['Concurrency']), int(x['Repeat'])))
    
    # Write CSV
    full_csv = os.path.join(out_dir, CSV_FILE)
    keys = ['Tool', 'Concurrency', 'Queries', 'Repeat', 'Elapsed (s)', 'QPS', 'RSS (KB)']
    
    with open(full_csv, 'w', newline='') as f:
        writer = csv.DictWriter(f, fieldnames=keys)
        writer.writeheader()
        writer.writerows(normalized)
        
    print(f"Summary written to {full_csv}")
    
    # Print distinct tool/concurrency avg qps
    import statistics
    
    # Group by Tool/Concurrency
    groups = {}
    for r in normalized:
        k = (r['Tool'], r['Concurrency'])
        if k not in groups: groups[k] = []
        groups[k].append(float(r['QPS']))
    
    print("\n=== Average QPS ===")
    print(f"{'Tool':<15} {'Workers':<10} {'Avg QPS':<15}")
    for k in sorted(groups.keys()):
        avg = statistics.mean(groups[k])
        print(f"{k[0]:<15} {k[1]:<10} {avg:.2f}")

if __name__ == "__main__":
    main()
