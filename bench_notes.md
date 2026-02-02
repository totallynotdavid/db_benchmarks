# Benchmark Notes & Rubric

## Summary ✅
- Goal: apples-to-apples scalability sweep across Rust, Go, Python, SQLite, Polars, PostgreSQL, Redis on the 2.4M joined dataset.
- Planned sweep: concurrency levels 100,200,...,1000; queries_per_worker = 100 (selected); repeats = 5.
- Measurements per run: elapsed seconds, total results, memory (RSS before/after). Use /usr/bin/time -v on WSL for peak RSS if available.

---

## Lessons from previous runs 💡
- Always run benchmarks from WSL local FS (avoid /mnt) — prevents cross-filesystem performance noise.
- Use repeatable dependency management (we use `uv` for Python runs) to ensure reproducibility.
- Avoid backgrounding without PID/log bookkeeping; use `nohup` or proper task wrappers and write PID/log files.
- Small micro-optimizations (Rust) can win single-threaded latency; scalability requires testing under high concurrency.
- Several old result CSVs were archived into `bench_archive/` to keep workspace clean.

---

## Evaluation Rubric (how we rank systems) 🔧
1. **Throughput** — requests per second at each concurrency level (higher is better).
2. **Latency** — median and P95 per-request latency (lower is better).
3. **Memory efficiency** — peak RSS and RAM per concurrent worker (lower is better).
4. **Scalability** — how throughput and latency change when increasing concurrency.
5. **Operational complexity** — effort to run and maintain (e.g., external services like Postgres/Redis vs single binary).
6. **Reproducibility** — consistent results across repeats.

Each benchmark run will record metrics to CSV and a per-run `bench_results/<tool>/concurrency-<N>/run-<i>.log` file.

---

## Next implementation steps (what I will do next) 🔜
- Parameterize benchmark scripts to accept CLI flags (`--data`, `--queries`, `--workers`, `--repeats`) — done for Python, Polars, SQLite, Postgres, Go in-memory, Redis.
- Consider converting CSV to Parquet for faster Polars runs; use `convert_to_parquet.py` to create `joined_full.parquet` in a memory-friendly, chunked way.
- Copy dataset into WSL local FS (`/home/$USER/bench_data/joined_full.csv`) and confirm path.
- Start required services in WSL (Postgres, Redis) and verify connectivity.
- Run controlled sweep sequentially per tool and collect logs; aggregate results to CSV and plots.

**Smoke tests:** Use `./run_smoke_all.sh` to invoke each tool's smoke script (run in WSL). Each tool folder also contains `smoke.sh` for targeted tests.

**Using `uv` projects:** Instead of passing `--with` on `uv run`, create the project environment with the `pyproject.toml` in the repo root and run `uv sync` once (or `uv sync --only <group>` for narrow installs). Then run `uv run <command>` (no `--with` needed). If this repo is not initialized as a `uv` project, run `uv init` first and then `uv sync`.

---

## Repository structure 🗂️
We've adopted a per-benchmark folder layout under `benchmarks/` to keep tool-specific code and helpers isolated and discoverable. Top-level folders are `polars`, `postgres`, `sqlite`, `redis`, `python`, `go`, `rust`, `clickhouse`, and `common`.

Per-folder conventions (short rubric):
- `tool/benchmark_<tool>.<ext>` — canonical benchmark runner (one per tool).
- `tool/create_*.py` or `tool/setup_*.sh` — data population scripts which are idempotent and document required services.
- `tool/utils.py` or `tool/utils/` — helpers used only by that tool.
- `tool/README.md` — quick start, smoke test command, required services and dependencies. *(Note: README files were removed from per-tool folders to keep the repo compact; use smoke.sh + `preflight.py` as the source of truth.)*

When to move a file into its tool folder (rubric):
1. **Canonical** — If the script is the canonical benchmark for a system (currently used in the sweep), move it in. ✅
2. **Reproducible** — Script is parameterized, has JSONL per-run logging, deterministic sampling, and a smoke test. ✅
3. **Independent** — Script does not rely on global undocumented state or magic paths (or is updated to accept `--data`/`--out-dir`). ✅
4. **Small shared utilities only** — Put only small, well-documented helpers in `common/`; prefer per-tool `utils/` for anything larger. ⚠️
5. **Archived/legacy** — Old or toy scripts should be moved to `bench_archive/` with a short README explaining why they are archived. 📦

If you want, I can proceed to:
- move remaining files into `benchmarks/` and update imports and CI references (I already moved the canonical scripts and updated notes), or
- show a proposed diff first before applying changes.

