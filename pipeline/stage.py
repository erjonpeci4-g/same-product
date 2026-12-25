"""Raw files -> checked daily prices, one row per shop chain, item and day. Bad files and bad rows go to quarantine.

python -m pipeline.stage [HR|RS|BG] [start of the day, like 2026-12]
A day is only read again if its raw file or the reading code changed, so running it twice changes nothing.
"""
import hashlib, io, json, sys, time, zipfile
from pathlib import Path

import duckdb
import pyarrow as pa

from . import barcode, sources as S
from .adapters import Rejected, bulgaria, croatia, serbia
from .fetch import RAW

DATA = RAW.parent
STAGE, QUARANTINE, TMP = DATA / 'stage', DATA / 'quarantine', DATA / 'tmp'
HERE = Path(__file__).parent


def code(reader):
    """Changes when the code that reads a country changes, so only that country is read again."""
    parts = [HERE / 'stage.py', HERE / 'barcode.py', HERE / 'adapters/__init__.py', HERE / f'adapters/{reader}.py']
    return hashlib.sha256(b''.join(p.read_bytes() for p in parts)).hexdigest()[:12]


CODE = {'HR': code('croatia'), 'RS': code('serbia'), 'BG': code('bulgaria')}
LIMIT = {'EUR': 2000, 'BGN': 4000, 'RSD': 240000}

# Why a row is not used. The first reason that fits is written down with it.
ROW_RULES = [
    ('no name', 'item NOT IN (SELECT item FROM items WHERE length(name) > 2)'),
    ('no price', 'price IS NULL AND promo IS NULL'),
    ('price below zero', 'price < 0 OR promo < 0'),
    ('price impossibly high', 'greatest(price, promo) > {limit}'),
    ('sale price above the regular price', 'promo > price * 1.001'),
]


def connect():
    db = duckdb.connect(config={'threads': 2, 'memory_limit': '2GB'})
    db.execute(f"SET temp_directory='{TMP.as_posix()}'")
    barcode.register(db)
    return db


def daily(db, country, chain, day, raw, currency, read):
    """Checks one chain and day, and writes its prices. Returns a short report."""
    no_barcode = country == 'BG' and chain not in S.BG_BARCODES
    out = STAGE / country / day / f'{chain}.parquet'
    note = out.with_suffix('.json')
    key = CODE[country] + raw['sha256'][:16]
    if note.exists() and json.loads(note.read_text(encoding='utf-8'))['key'] == key:
        return None
    out.parent.mkdir(parents=True, exist_ok=True)
    report = dict(country=country, chain=chain, day=day, key=key, file=raw['file'], url=raw['url'], fetched=raw['fetched'], currency=currency)
    try:
        read()
        case = ' '.join(f"WHEN {sql.format(limit=LIMIT[currency])} THEN '{why}'" for why, sql in ROW_RULES)
        db.execute(f'CREATE OR REPLACE TEMP TABLE judged AS SELECT *, CASE {case} END AS why FROM clean')
        rows, bad = db.execute('SELECT count(*), count(why) FROM judged').fetchone()
        report |= dict(rows=rows, bad=bad, why=dict(db.execute('SELECT why, count(*) FROM judged WHERE why IS NOT NULL GROUP BY 1').fetchall()))
        if rows < 20:
            raise Rejected(f'only {rows} rows')
        if bad > rows * .3:
            raise Rejected(f'{bad} of {rows} rows are unusable: {report["why"]}')
        if bad:
            q = QUARANTINE / 'rows' / country / day
            q.mkdir(parents=True, exist_ok=True)
            db.execute(f"COPY (SELECT * FROM judged WHERE why IS NOT NULL ORDER BY line LIMIT 5000) TO '{(q / f'{chain}.parquet').as_posix()}'")
        # The usual price is the one most shops of the chain ask, so it is a real price with a real line in the file.
        db.execute("""CREATE OR REPLACE TEMP TABLE prices AS SELECT item, price, promo, count(*) AS n, min(line) AS line, min(unit_price) AS unit_price
                      FROM judged WHERE why IS NULL AND item <> '' GROUP BY ALL""")
        db.execute("""CREATE OR REPLACE TEMP TABLE usual AS
            WITH a AS (SELECT item, sum(n) AS stores, sum(n) FILTER (promo IS NOT NULL) AS promo_stores, min(coalesce(promo, price)) AS lowest,
                              max(coalesce(price, promo)) AS highest FROM prices GROUP BY item),
                 r AS (SELECT item, price, sum(n) AS n, min(line) AS line, min(unit_price) AS unit_price FROM prices GROUP BY item, price
                       QUALIFY row_number() OVER (PARTITION BY item ORDER BY price IS NULL, sum(n) DESC, price) = 1),
                 s AS (SELECT item, promo FROM prices WHERE promo IS NOT NULL GROUP BY item, promo
                       QUALIFY row_number() OVER (PARTITION BY item ORDER BY sum(n) DESC, promo) = 1)
            SELECT * FROM a JOIN r USING (item) LEFT JOIN s USING (item)""")
        db.execute(f"""COPY (SELECT '{country}' AS country, '{chain}' AS chain, DATE '{day}' AS day, u.item, {'NULL' if no_barcode else f"barcode(i.code, '{chain}')"} AS barcode,
            i.name, i.brand, i.category, i.size, u.price, CASE WHEN u.promo_stores * 2 >= u.stores THEN u.promo END AS promo,
            u.lowest, u.highest, u.stores::INT AS stores, u.unit_price, i.vat, '{currency}' AS currency, u.line, '{raw['file']}' AS file
            FROM usual u JOIN items i USING (item) ORDER BY u.item) TO '{out.as_posix()}' (COMPRESSION zstd)""")
        report |= dict(ok=True, items=db.execute('SELECT count(*) FROM usual').fetchone()[0])
    except (Rejected, duckdb.InvalidInputException, pa.ArrowInvalid) as e:  # the file's fault. Our own bugs must stop the run
        out.unlink(missing_ok=True)
        report |= dict(ok=False, error=str(e)[:600])
        print(f'QUARANTINE {country} {chain} {day}: {str(e)[:200]}', flush=True)
    note.write_text(json.dumps(report, ensure_ascii=False), encoding='utf-8')
    return report


def raw_note(path):
    return json.loads(path.with_name(path.name + '.json').read_text(encoding='utf-8')) | dict(file=path.relative_to(RAW).as_posix())


def files(country, only=''):
    """Everything there is to read: (chain, day, note about the raw file, currency, how to read it)."""
    db = files.db
    if country == 'HR':
        for prices in sorted((RAW / 'HR').glob(f'{only}*/*.prices.csv.gz')):
            chain, products = prices.name.split('.')[0], prices.with_name(prices.name.replace('prices', 'products'))
            if chain in S.HR and Path(f'{prices}.json').exists() and Path(f'{products}.json').exists():
                pair = (products.as_posix(), prices.as_posix())
                yield chain, prices.parent.name, raw_note(prices), 'EUR', lambda c=chain, p=pair: croatia.read(db, p, c, None)
    if country == 'RS':
        for path in sorted((RAW / 'RS').glob('*/*.csv.gz'), reverse=True):
            chain = path.name.split('.')[0]
            if chain == 'lidl_ean' or not Path(f'{path}.json').exists():
                continue
            try:
                held = serbia.days(db, path.as_posix(), path.parent.name)
            except Rejected as e:
                held = {path.parent.name: None}
                broken = e
            for day, condition in held.items():
                def read(p=path.as_posix(), c=chain, w=condition):
                    if w is None:
                        raise broken
                    serbia.read(db, p, c, w)
                yield chain, day, raw_note(path), 'RSD', read
    if country == 'BG':
        for path in sorted((RAW / 'BG').glob(f'{only}*.zip')):
            if not Path(f'{path}.json').exists():
                continue
            day, note = path.name[:10], raw_note(path)
            with zipfile.ZipFile(path) as z:
                for info in z.infolist():
                    number = info.filename.rsplit('_', 1)[-1].removesuffix('.csv')
                    if number not in S.BG:
                        continue
                    chain = S.BG[number][0]
                    def read(name=info.filename, c=chain, d=day, p=path):
                        t = TMP / f'{c}-{d}.csv'
                        with zipfile.ZipFile(p) as z2:
                            t.write_bytes(z2.read(name))
                        try:
                            bulgaria.read(db, t.as_posix(), c, d)
                        finally:
                            t.unlink()
                    yield chain, day, note | dict(file=f"{note['file']}#{info.filename}".replace("'", ''), sha256=f'{info.CRC:08x}{info.file_size:08x}'), bulgaria.currency(day), read


def run(countries=('HR', 'RS', 'BG'), only=''):
    TMP.mkdir(parents=True, exist_ok=True)
    t, done, rows, seen = time.time(), 0, 0, set()
    files.db = db = connect()
    for country in countries:
        for chain, day, raw, currency, read in files(country, only):
            if (country, chain, day) in seen:  # an older download of the same day
                continue
            seen.add((country, chain, day))
            r = daily(db, country, chain, day, raw, currency, read)
            if r:
                done, rows = done + 1, rows + r.get('rows', 0)
    print(f'{done} new chain-days, {rows:,} shop prices read in {time.time() - t:.0f} s, {len(seen) - done} already up to date')


if __name__ == '__main__':
    run(sys.argv[1:2] or ('HR', 'RS', 'BG'), *sys.argv[2:3])
