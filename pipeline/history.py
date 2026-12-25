"""Checked daily prices -> the price history, an Apache Iceberg table. Then: prices as periods instead of daily copies.

python -m pipeline.history
Every chain and day passes three tests before it may enter. Each load is one Iceberg commit: readers see all of it or
nothing, a reloaded day replaces itself, and `python -m pipeline.history undo` goes back to the state before the last load.
"""
import json, sys, time
from datetime import date

import pyarrow as pa
import pyarrow.parquet as pq
from pyiceberg.catalog.sql import SqlCatalog
from pyiceberg.expressions import And, EqualTo, In

from .reference import BGN, OUT as REFERENCE, rate_on
from .stage import DATA, STAGE, connect

LAKE = DATA / 'lake'
HELD = DATA / 'quarantine' / 'days.json'
PERIODS = DATA / 'periods.parquet'
FIELDS = ['country', 'chain', 'day', 'item', 'barcode', 'name', 'brand', 'category', 'size', 'price', 'promo', 'lowest', 'highest',
          'stores', 'unit_price', 'vat', 'currency', 'euro', 'promo_euro', 'line', 'file']


def catalog():
    LAKE.mkdir(parents=True, exist_ok=True)
    return SqlCatalog('same_product', uri=f'sqlite:///{(LAKE / "catalog.db").as_posix()}', warehouse=LAKE.as_uri().replace('file:///', 'file://'))


def notes():
    for p in STAGE.glob('*/*/*.json'):
        yield p, json.loads(p.read_text(encoding='utf-8'))


def tests(db, rates):
    """Looks at every chain's days next to each other. A day that does not fit its own neighbours is held back."""
    db.execute('CREATE OR REPLACE TEMP TABLE rate (day DATE, currency VARCHAR, per_euro DOUBLE)')
    days = [d for (d,) in db.execute('SELECT DISTINCT day::VARCHAR FROM staged').fetchall()]
    db.executemany('INSERT INTO rate VALUES (?, ?, ?)', [(d, c, r) for d in days for c, r in (('EUR', 1.0), ('BGN', BGN), ('RSD', rate_on(rates, d)))])
    db.execute('CREATE OR REPLACE TEMP VIEW euro AS SELECT s.*, s.price / per_euro AS euro, s.promo / per_euro AS promo_euro FROM staged s JOIN rate USING (day, currency)')
    held = {}
    for country, chain, day, n, usual in db.execute("""WITH c AS (SELECT country, chain, day, count(*) AS n FROM staged GROUP BY ALL)
            SELECT country, chain, day::VARCHAR, n, median(n) OVER (PARTITION BY country, chain) AS usual FROM c QUALIFY n < usual * 0.5""").fetchall():
        held[country, chain, day] = f'only {n} items, this shop usually lists {usual:.0f}'
    for country, chain, day, copies in db.execute("""SELECT country, chain, day::VARCHAR, count(*) - count(DISTINCT item) AS copies FROM staged
            GROUP BY ALL HAVING copies > 0""").fetchall():
        held[country, chain, day] = f'{copies} items listed twice'
    # The same goods cannot all cost twice as much a month later: that is a wrong currency, not a price rise.
    # Walk back from the newest list and compare each day with the next good one, so only the odd day is held and not its neighbour.
    db.execute("""CREATE OR REPLACE TEMP TABLE step AS
        WITH d AS (SELECT country, chain, day, row_number() OVER (PARTITION BY country, chain ORDER BY day) AS k FROM (SELECT DISTINCT country, chain, day FROM euro)),
             e AS (SELECT country, chain, item, k, day, coalesce(euro, promo_euro) AS euro FROM euro JOIN d USING (country, chain, day))
        SELECT a.country, a.chain, a.day, b.day AS later, median(a.euro / b.euro) AS step FROM e a JOIN e b
        ON a.country = b.country AND a.chain = b.chain AND a.item = b.item AND b.k - a.k BETWEEN 1 AND 3 GROUP BY ALL""")
    steps = {}
    for country, chain, day, later, step in db.execute('SELECT country, chain, day::VARCHAR, later::VARCHAR, step FROM step ORDER BY 1, 2, 3 DESC, 4').fetchall():
        steps.setdefault((country, chain, day), []).append((later, step))
    for (country, chain, day), later in steps.items():
        good = [s for d, s in later if (country, chain, d) not in held]
        if good and not .8 <= good[0] <= 1.25 and (country, chain, day) not in held:
            held[country, chain, day] = f'all prices are {good[0]:.2f}x those of the next list: wrong currency?'
    return held


def load():
    t, db = time.time(), connect()
    rates = json.loads(REFERENCE.read_text(encoding='utf-8'))['rsd']['rates']
    db.execute(f"CREATE TEMP TABLE staged AS SELECT * FROM read_parquet('{(STAGE / '*/*/*.parquet').as_posix()}', union_by_name=true)")
    held = tests(db, rates)
    good = {(n['country'], n['chain'], n['day']): n['key'] for _, n in notes() if n.get('ok') and (n['country'], n['chain'], n['day']) not in held}
    cat = catalog()
    cat.create_namespace_if_not_exists('shop')
    empty = db.sql(f"SELECT {', '.join(FIELDS)} FROM euro LIMIT 0").to_arrow_table()
    table = cat.create_table_if_not_exists('shop.prices', schema=empty.schema)
    if not table.spec().fields:
        with table.update_spec() as spec:
            spec.add_identity('country')
            spec.add_identity('day')
        table = cat.load_table('shop.prices')
    loaded = json.loads(table.properties.get('loaded', '{}'))
    want = {'/'.join(k): v for k, v in good.items()}
    changed = {tuple(k.split('/')) for k in want.keys() | loaded.keys() if want.get(k) != loaded.get(k)}
    parts = sorted({(c, d) for c, _, d in changed})
    if parts:
        db.execute('CREATE OR REPLACE TEMP TABLE good (country VARCHAR, chain VARCHAR, day DATE)')
        db.executemany('INSERT INTO good VALUES (?, ?, ?)', [list(k) for k in good if (k[0], k[2]) in set(parts)])
        new = db.sql(f"SELECT {', '.join(FIELDS)} FROM euro JOIN good USING (country, chain, day) ORDER BY country, day, chain, item").to_arrow_table()
        with table.transaction() as tx:
            if loaded:
                for country in {c for c, _ in parts}:
                    tx.delete(And(EqualTo('country', country), In('day', [date.fromisoformat(d) for c, d in parts if c == country])))
            tx.append(new)
            now = table.current_snapshot()
            tx.set_properties(loaded=json.dumps(want), **({'before': str(now.snapshot_id), 'loaded_before': json.dumps(loaded)} if now else {}))
    HELD.parent.mkdir(parents=True, exist_ok=True)
    HELD.write_text(json.dumps([dict(country=c, chain=s, day=d, why=w) for (c, s, d), w in sorted(held.items())], ensure_ascii=False, indent=1), encoding='utf-8')
    print(f'{len(parts)} country-days loaded, {len(held)} chain-days held back, {time.time() - t:.0f} s')
    return len(parts)


def scan():
    return catalog().load_table('shop.prices').scan()


def periods():
    """'1.99 from June to September' instead of four daily copies. A gap in the lists or a new price starts a new period."""
    t, db = time.time(), connect()
    prices = scan().to_arrow()
    db.register('prices', prices)
    db.execute(f"""COPY (
        WITH n AS (SELECT DISTINCT country, chain, day FROM prices), n2 AS (SELECT *, row_number() OVER (PARTITION BY country, chain ORDER BY day) AS k FROM n),
             p AS (SELECT p.country, p.chain, p.item, p.price, p.promo, p.day, k,
                          k - row_number() OVER (PARTITION BY p.country, p.chain, p.item, p.price, p.promo ORDER BY k) AS run
                   FROM prices p JOIN n2 USING (country, chain, day))
        SELECT country, chain, item, price, promo, min(day) AS first_seen, max(day) AS last_seen, count(*) AS times
        FROM p GROUP BY country, chain, item, price, promo, run ORDER BY country, chain, item, first_seen
    ) TO '{PERIODS.as_posix()}' (COMPRESSION zstd)""")
    n = pq.ParquetFile(PERIODS).metadata.num_rows
    print(f'{prices.num_rows:,} daily prices -> {n:,} periods ({n / prices.num_rows:.0%}), {time.time() - t:.0f} s')
    return prices.num_rows, n


def undo():
    table = catalog().load_table('shop.prices')
    before = table.properties.get('before')
    if not before:
        sys.exit('There is no earlier state to go back to.')
    table.manage_snapshots().set_current_snapshot(int(before)).commit()
    with table.transaction() as tx:
        tx.set_properties(loaded=table.properties['loaded_before'])
        tx.remove_properties('before', 'loaded_before')
    print(f'back to state {before}')


if __name__ == '__main__':
    if sys.argv[1:] == ['undo']:
        undo()
    else:
        load()
        periods()
