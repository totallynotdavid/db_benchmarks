#!/usr/bin/env bash
set -e

# Create table
./clickhouse client --query "DROP TABLE IF EXISTS joined_data"
./clickhouse client --query "
CREATE TABLE joined_data (
    documento String,
    razon_social String,
    nombres String,
    apellidos String,
    ruc String,
    razon_excel String,
    nombres_excel String,
    apellidos_excel String,
    phones String
) ENGINE = MergeTree()
ORDER BY documento
"

echo "Importing data..."
# Use tail -n +2 to skip header
tail -n +2 joined_full.csv | ./clickhouse client --query "INSERT INTO joined_data FORMAT CSV"

echo "Optimizing..."
./clickhouse client --query "OPTIMIZE TABLE joined_data FINAL"
echo "Done."
