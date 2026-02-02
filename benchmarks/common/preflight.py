#!/usr/bin/env python3
"""Preflight checks for benchmark environment.

Checks:
 - Python packages: polars, psutil, psycopg2, redis
 - Services: Postgres (default testdb@localhost:5432), Redis (localhost:6379), ClickHouse (localhost:8123)

Exit code 0 if all requested checks pass, non-zero otherwise.
"""
import argparse
import sys

parser = argparse.ArgumentParser(description='Preflight checks for benchmark environment')
parser.add_argument('--postgres', action='store_true', help='Check Postgres connectivity')
parser.add_argument('--redis', action='store_true', help='Check Redis connectivity')
parser.add_argument('--clickhouse', action='store_true', help='Check ClickHouse connectivity')
parser.add_argument('--packages', action='store_true', help='Check Python packages (polars, psutil, psycopg2, redis)')
parser.add_argument('--all', action='store_true', help='Run all checks')
args = parser.parse_args()

errors = []

if args.packages or args.all:
    try:
        import polars
    except Exception as e:
        errors.append(f'polars missing: {e}')
    try:
        import psutil
    except Exception as e:
        errors.append(f'psutil missing: {e}')
    try:
        import psycopg2
    except Exception as e:
        errors.append(f'psycopg2 missing: {e}')
    try:
        import redis
    except Exception as e:
        errors.append(f'redis missing: {e}')

if args.postgres or args.all:
    try:
        import psycopg2
        conn = psycopg2.connect(dbname='testdb', user='postgres', password='postgres', host='localhost', port='5432')
        conn.close()
    except Exception as e:
        errors.append(f'Postgres not reachable: {e}')

if args.redis or args.all:
    try:
        import redis
        r = redis.Redis(host='localhost', port=6379)
        r.ping()
    except Exception as e:
        errors.append(f'Redis not reachable: {e}')

if args.clickhouse or args.all:
    try:
        import clickhouse_connect
        client = clickhouse_connect.get_client(host='localhost', port=8123)
        # a lightweight ping is the get_server_info call
        client.get_server_info()
    except Exception as e:
        errors.append(f'ClickHouse not reachable: {e}')

if errors:
    print('Preflight FAILED:')
    for e in errors:
        print(' -', e)
    sys.exit(2)

print('Preflight OK')
sys.exit(0)
