#!/usr/bin/env python3
"""Convert a large CSV to Parquet in a memory-friendly chunked way.

Usage: python3 convert_to_parquet.py --input joined_full.csv --output joined_full.parquet --chunk-size 100000
"""
import argparse
import os
import sys

try:
    import pandas as pd
    import pyarrow as pa
    import pyarrow.parquet as pq
except Exception as e:
    print("Missing dependency: please install pandas and pyarrow (pip install pandas pyarrow)")
    raise


def csv_to_parquet(input_path, output_path, chunk_size=100000, compression='snappy', overwrite=False):
    if os.path.exists(output_path):
        if overwrite:
            os.remove(output_path)
        else:
            raise FileExistsError(f"Output {output_path} already exists (use --overwrite)")

    writer = None
    rows = 0
    for i, chunk in enumerate(pd.read_csv(input_path, chunksize=chunk_size, dtype=str)):
        # Convert all columns to strings to avoid type guessing differences
        chunk = chunk.where(pd.notnull(chunk), None)
        table = pa.Table.from_pandas(chunk)
        if writer is None:
            writer = pq.ParquetWriter(output_path, table.schema, compression=compression)
        writer.write_table(table)
        rows += len(chunk)
        print(f"Wrote chunk {i+1} ({len(chunk)} rows), total so far: {rows}")
    if writer:
        writer.close()
    print(f"Finished writing {rows} rows to {output_path}")


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='Convert CSV to Parquet (chunked)')
    parser.add_argument('--input', required=True)
    parser.add_argument('--output', required=True)
    parser.add_argument('--chunk-size', type=int, default=100000)
    parser.add_argument('--compression', default='snappy')
    parser.add_argument('--overwrite', action='store_true')
    args = parser.parse_args()

    csv_to_parquet(args.input, args.output, chunk_size=args.chunk_size, compression=args.compression, overwrite=args.overwrite)
