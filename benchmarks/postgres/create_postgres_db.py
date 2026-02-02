#!/usr/bin/env python3
"""Create and populate Postgres DB from joined CSV and build indexes optimized for search.

Usage:
  python3 create_postgres_db.py --data /home/dubu/bench_data/joined_full.csv --db testdb --user postgres --password postgres

Requirements:
 - psycopg2 installed
 - PostgreSQL server running and reachable

Indexes created:
 - btree on documento
 - btree on ruc
 - trigram GIN index on lower(nombres) and lower(apellidos] (requires pg_trgm)
"""

import argparse
import psycopg2
import os

parser = argparse.ArgumentParser(description='Create and populate Postgres DB for benchmarks')
parser.add_argument('--data', required=True)
parser.add_argument('--host', default='localhost')
parser.add_argument('--port', default=5432, type=int)
parser.add_argument('--db', default='testdb')
parser.add_argument('--user', default='postgres')
parser.add_argument('--password', default='postgres')
args = parser.parse_args()

conn = psycopg2.connect(dbname=args.db, user=args.user, password=args.password, host=args.host, port=args.port)
cur = conn.cursor()

cur.execute("DROP TABLE IF EXISTS joined_data")
cur.execute("""
CREATE TABLE joined_data (
    documento TEXT,
    razon_social TEXT,
    nombres TEXT,
    apellidos TEXT,
    ruc TEXT,
    razon_excel TEXT,
    nombres_excel TEXT,
    apellidos_excel TEXT,
    phones TEXT
)
""")
conn.commit()

# Use COPY for fast import
with open(args.data, 'r', encoding='utf-8') as f:
    # Skip header in CSV
    header = f.readline()
    cur.copy_expert("COPY joined_data FROM STDIN WITH (FORMAT csv, HEADER false)", f)
conn.commit()

# Create useful indexes
cur.execute("CREATE INDEX IF NOT EXISTS idx_joined_documento ON joined_data(documento)")
cur.execute("CREATE INDEX IF NOT EXISTS idx_joined_ruc ON joined_data(ruc)")

# Enable pg_trgm and create GIN trigram indexes for ILIKE (fuzzy) searches on lowercased names
cur.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
cur.execute("CREATE INDEX IF NOT EXISTS idx_joined_nombres_trgm ON joined_data USING gin (lower(nombres) gin_trgm_ops)")
cur.execute("CREATE INDEX IF NOT EXISTS idx_joined_apellidos_trgm ON joined_data USING gin (lower(apellidos) gin_trgm_ops)")
conn.commit()

# Analyze to update statistics
cur.execute("ANALYZE joined_data")
conn.commit()

cur.close()
conn.close()
print('Postgres DB populated and indexed.')
