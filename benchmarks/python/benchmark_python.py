#!/usr/bin/env python3

import time
import pandas as pd
import polars as pl
from typing import List, Dict, Tuple
from dataclasses import dataclass

@dataclass
class PhoneRecord:
    id: int
    documento: str
    celular: str
    operador: str
    plan: str
    fecha: str

@dataclass
class RepRecord:
    ruc: str
    documento: str
    nro_documento: str
    nombre: str
    cargo: str
    fecha_desde: str
    telefono_ibk: str
    telefono_cip: str
    telefono1: str

def load_phones_pandas(filename: str, limit: int = 100000) -> List[PhoneRecord]:
    df = pd.read_csv(filename, encoding='latin-1', nrows=limit)
    return [
        PhoneRecord(
            id=int(row['ID']),
            documento=str(row['DOCUMENTO']),
            celular=str(row['CELULAR']),
            operador=row['OPERADOR'],
            plan=row['PLAN'],
            fecha=row['FECHA']
        )
        for _, row in df.iterrows()
    ]

def load_phones_polars(filename: str, limit: int = 100000) -> List[PhoneRecord]:
    df = pl.read_csv(filename, encoding='latin-1', n_rows=limit,
                    schema_overrides={'DOCUMENTO': pl.Utf8, 'CELULAR': pl.Utf8})
    return [
        PhoneRecord(
            id=row['ID'],
            documento=row['DOCUMENTO'],
            celular=row['CELULAR'],
            operador=row['OPERADOR'],
            plan=row['PLAN'],
            fecha=row['FECHA']
        )
        for row in df.iter_rows(named=True)
    ]

def load_representantes_pandas(filename: str, limit: int = 50000) -> List[RepRecord]:
    df = pd.read_csv(filename, sep='|', nrows=limit)
    return [
        RepRecord(
            ruc=str(row.get('ruc', '')),
            documento=str(row.get('documento', '')),
            nro_documento=str(row.get('nro_documento', '')),
            nombre=str(row.get('nombre', '')),
            cargo=str(row.get('cargo', '')),
            fecha_desde=str(row.get('fecha_desde', '')),
            telefono_ibk=str(row.get('TELEFONO_IBK', '')),
            telefono_cip=str(row.get('TELEFONO_CIP', '')),
            telefono1=str(row.get('TELEFONO1', ''))
        )
        for _, row in df.iterrows()
    ]

def load_representantes_polars(filename: str, limit: int = 50000) -> List[RepRecord]:
    df = pl.read_csv(filename, separator='|', n_rows=limit)
    return [
        RepRecord(
            ruc=row['ruc'],
            documento=row['documento'],
            nro_documento=row['nro_documento'],
            nombre=row['nombre'],
            cargo=row['cargo'],
            fecha_desde=row['fecha_desde'],
            telefono_ibk=row['TELEFONO_IBK'],
            telefono_cip=row['TELEFONO_CIP'],
            telefono1=row['TELEFONO1']
        )
        for row in df.iter_rows(named=True)
    ]

def filter_by_operator(phones: List[PhoneRecord], operador: str) -> List[PhoneRecord]:
    return [p for p in phones if p.operador == operador]

def join_phones_to_reps(phones: List[PhoneRecord], reps: List[RepRecord]) -> List[str]:
    rep_map = {r.documento: r for r in reps}
    result = []
    for phone in phones:
        if phone.documento in rep_map:
            rep = rep_map[phone.documento]
            result.append(f"{phone.documento},{rep.nombre},{phone.celular}")
    return result

def search_by_documento(phones: List[PhoneRecord], documento: str) -> List[PhoneRecord]:
    return [p for p in phones if p.documento == documento]

def group_by_operator(phones: List[PhoneRecord]) -> Dict[str, int]:
    stats = {}
    for phone in phones:
        stats[phone.operador] = stats.get(phone.operador, 0) + 1
    return stats

def benchmark_python():
    print("=== Python Performance Benchmark ===")

    # Test with pandas
    print("\n--- Pandas ---")
    start = time.time()
    phones_pd = load_phones_pandas("data/celulares.txt", 100000)
    load_pd = time.time() - start
    print(".3f")

    start = time.time()
    reps_pd = load_representantes_pandas("data/Representantes_ENRIQUECIDO.txt", 50000)
    load_rep_pd = time.time() - start
    print(".3f")

    start = time.time()
    claro_pd = filter_by_operator(phones_pd, "CLARO")
    filter_pd = time.time() - start
    print(".3f")

    start = time.time()
    joined_pd = join_phones_to_reps(phones_pd[:10000], reps_pd[:5000])
    join_pd = time.time() - start
    print(".3f")

    start = time.time()
    found_pd = search_by_documento(phones_pd, "43269801")
    search_pd = time.time() - start
    print(".3f")

    start = time.time()
    stats_pd = group_by_operator(phones_pd)
    group_pd = time.time() - start
    print(".3f")

    # Test with polars
    print("\n--- Polars ---")
    start = time.time()
    phones_pl = load_phones_polars("data/celulares.txt", 100000)
    load_pl = time.time() - start
    print(".3f")

    start = time.time()
    reps_pl = load_representantes_polars("data/Representantes_ENRIQUECIDO.txt", 50000)
    load_rep_pl = time.time() - start
    print(".3f")

    start = time.time()
    claro_pl = filter_by_operator(phones_pl, "CLARO")
    filter_pl = time.time() - start
    print(".3f")

    start = time.time()
    joined_pl = join_phones_to_reps(phones_pl[:10000], reps_pl[:5000])
    join_pl = time.time() - start
    print(".3f")

    start = time.time()
    found_pl = search_by_documento(phones_pl, "43269801")
    search_pl = time.time() - start
    print(".3f")

    start = time.time()
    stats_pl = group_by_operator(phones_pl)
    group_pl = time.time() - start
    print(".3f")

    # Summary
    print("\n=== Performance Comparison ===")
    print("Operation         | Pandas (s) | Polars (s) | Speedup")
    print("-" * 55)
    print(".3f")
    print(".3f")
    print(".3f")
    print(".3f")
    print(".3f")
    print(".3f")

if __name__ == "__main__":
    benchmark_python()