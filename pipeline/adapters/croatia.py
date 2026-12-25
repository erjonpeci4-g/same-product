"""Croatia: products.csv and prices.csv per chain and day.

Careful: when an item is on sale, the archive writes the sale price into the normal price column too. The normal price is then
simply not known, so it stays empty here instead of passing a sale price off as the normal one.
"""
from . import Rejected, all_read

PRODUCTS = ['product_id', 'barcode', 'name', 'brand', 'category', 'unit', 'quantity']
PRICES = ['store_id', 'product_id', 'price', 'unit_price', 'best_price_30', 'anchor_price', 'special_price']  # later files add more
CURRENCY = 'EUR'


def read(db, files, chain, day):
    products, prices = files
    for path, want in ((products, PRODUCTS), (prices, PRICES)):
        got = [c[0] for c in db.execute(f"DESCRIBE SELECT * FROM read_csv('{path}', all_varchar=true, header=true, delim=',')").fetchall()]
        if got[:len(want)] != want:
            raise Rejected(f'HR {chain}: columns changed. Expected {want}, got {got}')
    db.execute(f"""CREATE OR REPLACE TEMP TABLE clean AS SELECT row_number() OVER () AS line, store_id AS store, product_id AS item,
        CASE WHEN try_cast(special_price AS DOUBLE) = try_cast(price AS DOUBLE) THEN NULL ELSE nullif(try_cast(price AS DOUBLE), 0) END AS price, nullif(try_cast(special_price AS DOUBLE), 0) AS promo, try_cast(unit_price AS DOUBLE) AS unit_price
        FROM read_csv('{prices}', all_varchar=true, header=true, delim=',', parallel=false)""")
    db.execute(f"""CREATE OR REPLACE TEMP TABLE items AS
        SELECT product_id AS item, any_value(barcode) AS code, any_value(trim(name)) AS name, any_value(nullif(trim(brand), '')) AS brand,
               any_value(category) AS category, any_value(concat_ws(' ', quantity, unit)) AS size, NULL::DOUBLE AS vat
        FROM read_csv('{products}', all_varchar=true, header=true, delim=',') GROUP BY product_id""")
    all_read(db.execute('SELECT count(*) FROM clean').fetchone()[0], prices, f'HR {chain}')
