#!/usr/bin/env bash
set -e

# Cleanup previous
rm -rf pgdata

# Init
echo "Initializing Postgres..."
initdb -D pgdata -U postgres --auth=trust

# Start
echo "Starting Postgres..."
pg_ctl -D pgdata -l pg.log start -o "-p 5432"

# Wait for ready
echo "Waiting for Postgres..."
sleep 5

echo "Creating DB..."
createdb -U postgres testdb

# POPULATE DB
echo "Populating DB..."
# Need updated population script path or copied file
# We are in ~/bench_workspace and joined_full.csv is there.
# Script is benchmarks/postgres/create_postgres_db.py
uv run python3 benchmarks/postgres/create_postgres_db.py --data joined_full.csv --host localhost --db testdb --user postgres --password postgres

echo "Postgres Ready."
