#!/usr/bin/env bash
set -e
for s in benchmarks/*/smoke.sh; do
  echo "Running smoke: $s"
  if [ -f "$s" ]; then
    dir=$(dirname "$s")
    (cd "$dir" && bash "$(basename "$s")") || echo "Smoke failed for $s (continuing)"
  fi
done

echo "All smoke scripts invoked (some may fail if services are missing)."