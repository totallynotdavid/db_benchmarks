#!/usr/bin/env bash
# Smoke for Go
go run benchmark_go_inmem.go --data /tmp/joined_sample.csv --workers 2 --queries 10 --out-dir bench_results/go/smoke
