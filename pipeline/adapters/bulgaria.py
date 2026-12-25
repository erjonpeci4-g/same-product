"""Bulgaria: one zip a day, one CSV per chain. There is no barcode column, only the shop's own code."""
import csv, io

import pyarrow as pa
import pyarrow.csv as pacsv

from . import all_read, check_header, number

HEADER = ['Населено място', 'Търговски обект', 'Наименование на продукта', 'Код на продукта', 'Категория', 'Цена на дребно', 'Цена в промоция']


def currency(day):
    return 'EUR' if day >= '2026-01-01' else 'BGN'


def read(db, path, chain, day):
    with open(path, encoding='utf-8-sig', errors='replace', newline='') as f:
        check_header(next(csv.reader(io.StringIO(f.readline()))), HEADER, f'BG {chain}')
    # Arrow and not DuckDB: with these quotes DuckDB's reader silently dropped up to 97% of the rows of some shops.
    table = pacsv.read_csv(path, pacsv.ReadOptions(column_names=[f'c{i}' for i in range(7)], skip_rows=1),
                           pacsv.ParseOptions(newlines_in_values=False, invalid_row_handler=lambda row: 'skip'),
                           pacsv.ConvertOptions(column_types={f'c{i}': pa.string() for i in range(7)}))
    all_read(table.num_rows, path, f'BG {chain}')
    db.execute('SELECT 1').fetchall()  # closes the last result: DuckDB will not take a table while one is open
    db.register('raw_table', table)
    db.execute(f"""CREATE OR REPLACE TEMP TABLE clean AS
        SELECT row_number() OVER () AS line, trim(c1) AS store, trim(c3) AS item, {number('c5')} AS price, {number('c6')} AS promo,
               NULL::DOUBLE AS unit_price FROM raw_table""")
    db.execute("""CREATE OR REPLACE TEMP TABLE items AS
        SELECT trim(c3) AS item, item AS code, min(regexp_replace(trim(c2), '\\s+', ' ', 'g')) AS name, NULL::VARCHAR AS brand,
               min(trim(c4)) AS category, NULL::VARCHAR AS size, 20.0 AS vat FROM raw_table GROUP BY 1""").fetchall()
    db.unregister('raw_table')
