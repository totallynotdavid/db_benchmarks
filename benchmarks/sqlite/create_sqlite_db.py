#!/usr/bin/env python3
"""Create and populate SQLite DB from joined CSV and build indexes optimized for search.

Usage:
  python3 create_sqlite_db.py --data joined_full.csv --db joined.db

This creates a `joined_data` table and adds:
 - index on documento
 - index on ruc
 - additional lowercased name columns (`nombres_lwr`, `apellidos_lwr`) with indexes for fast LIKE searches
"""
import argparse
import sqlite3
import csv

parser = argparse.ArgumentParser(description='Create and populate SQLite DB for benchmarks')
parser.add_argument('--data', required=True)
parser.add_argument('--db', default='joined.db')
args = parser.parse_args()

conn = sqlite3.connect(args.db)
cur = conn.cursor()

cur.execute('DROP TABLE IF EXISTS joined_data')
cur.execute('''
CREATE TABLE joined_data (
  documento TEXT,
  razon_social TEXT,
  nombres TEXT,
  apellidos TEXT,
  ruc TEXT,
  razon_excel TEXT,
  nombres_excel TEXT,
  apellidos_excel TEXT,
  phones TEXT,
  nombres_lwr TEXT,
  apellidos_lwr TEXT
)
''')
conn.commit()

# bulk insert in transaction
with open(args.data, 'r', encoding='utf-8') as f:
    reader = csv.reader(f)
    next(reader)  # skip header
    batch = []
    for row in reader:
        nomes = row[2] if len(row) > 2 else ''
        apells = row[3] if len(row) > 3 else ''
        batch.append((row[0], row[1], nomes, apells, row[4] if len(row) > 4 else '', row[5] if len(row) > 5 else '', row[6] if len(row) > 6 else '', row[7] if len(row) > 7 else '', row[8] if len(row) > 8 else '', (nomes or '').lower(), (apells or '').lower()))
        if len(batch) >= 10000:
            cur.executemany('INSERT INTO joined_data VALUES (?,?,?,?,?,?,?,?,?,?,?)', batch)
            conn.commit()
            batch = []
    if batch:
        cur.executemany('INSERT INTO joined_data VALUES (?,?,?,?,?,?,?,?,?,?,?)', batch)
        conn.commit()

# Create indexes
cur.execute('CREATE INDEX IF NOT EXISTS idx_doc ON joined_data(documento)')
cur.execute('CREATE INDEX IF NOT EXISTS idx_ruc ON joined_data(ruc)')
cur.execute('CREATE INDEX IF NOT EXISTS idx_nombres_lwr ON joined_data(nombres_lwr)')
cur.execute('CREATE INDEX IF NOT EXISTS idx_apellidos_lwr ON joined_data(apellidos_lwr)')
conn.commit()
cur.close()
conn.close()
print('SQLite DB populated and indexed.')
