import clickhouse_connect
import argparse
import sys

def create_db():
    parser = argparse.ArgumentParser(description='Populate ClickHouse DB')
    parser.add_argument('--data', required=True)
    parser.add_argument('--host', default='localhost')
    parser.add_argument('--port', default=8123, type=int)
    parser.add_argument('--user', default='default')
    parser.add_argument('--password', default='')
    args = parser.parse_args()

    try:
        client = clickhouse_connect.get_client(host=args.host, port=args.port, username=args.user, password=args.password)
    except Exception as e:
        print(f"Failed to connect: {e}")
        sys.exit(1)

    print("Creating table joined_data...")
    client.command("DROP TABLE IF EXISTS joined_data")
    client.command("""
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
    """)

    print(f"Loading data from {args.data}...")
    # ClickHouse can import CSV directly efficiently
    # We'll use the client's raw insert capability or insert_file if available, 
    # but specific client libraries vary. Let's use a query with input format.
    # Actually, clickhouse-connect supports inserting pandas/arrow. 
    # For large CSV, we can stream chunks or let server read if file is local to server.
    # Since we are local, we can theoretically use 'INSERT FROM FILE' if permission allows, 
    # but streaming is safer.
    
    # Simple chunked read
    import csv
    batch_size = 5000
    batch = []
    
    with open(args.data, 'r', encoding='utf-8') as f:
        reader = csv.reader(f)
        header = next(reader) # skip header
        
        for row in reader:
            # Ensure row length matches schema (9 cols)
            # data structure: doc, razon, nomes, apell, ruc, raz_ex, nom_ex, apell_ex, phones
            # CSV might have more or less, assuming standard joined_full.csv matches create_sqlite_db expectations
            # row[0]..row[8] ideally.
            if len(row) < 9:
                row = row + [''] * (9 - len(row))
            batch.append(row[:9])
            
            if len(batch) >= batch_size:
                client.insert('joined_data', batch, column_names=[
                    'documento', 'razon_social', 'nombres', 'apellidos', 'ruc', 
                    'razon_excel', 'nombres_excel', 'apellidos_excel', 'phones'
                ])
                print(f"Inserted {batch_size} rows...")
                batch = []
        
        if batch:
            client.insert('joined_data', batch, column_names=[
                'documento', 'razon_social', 'nombres', 'apellidos', 'ruc', 
                'razon_excel', 'nombres_excel', 'apellidos_excel', 'phones'
            ])
            print("Final batch inserted.")

    print("Optimizing table...")
    client.command("OPTIMIZE TABLE joined_data FINAL")
    print("ClickHouse DB populated.")

if __name__ == '__main__':
    create_db()
