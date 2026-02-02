#!/usr/bin/env bash
# Smoke for Rust
cargo run --manifest-path rust_simple/Cargo.toml -- --data /tmp/joined_sample.csv --workers 2 --queries-per-worker 5 --out-dir bench_results/rust/smoke
