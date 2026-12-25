"""History + matches -> the one small file the app reads. Nothing is published if the last checks fail.

python -m pipeline.publish
A product goes in when shops in at least two countries sell it today. Doubtful ones are left out and counted:
shops that disagree about the size, prices too far apart to be the same pack, and goods that a whole country only shows on sale.
"""
import json, re, sqlite3, statistics, sys, time, zlib
from collections import Counter, defaultdict
from datetime import date
from pathlib import Path

from match.names import plain, same_size, size

from . import sources as S
from .history import HELD, scan
from .reference import OUT as REFERENCE, rate_on
from .stage import DATA, RAW, connect

APP = Path(__file__).resolve().parent.parent / 'app' / 'data.sqlite'
MATCHES = DATA / 'matches.parquet'
CHECKED = APP.parent.parent / 'match' / 'measured.json'
DOUBT = DATA / 'quarantine' / 'products.json'
FAR = 3  # the same pack does not cost three times as much next door; a tray of 24 cans next to one can does
NAMES = {('HR', c): n for c, n in S.HR.items()} | {('RS', c): v[0] for c, v in S.RS.items()} | {('BG', c): n for c, n in S.BG.values()}
SHELVES = [('Milk, cheese and eggs', 'mleko', 6, 14), ('Sweets and cereals', 'slatki', 66, 69), ('Coffee, tea and soft drinks', 'bezalkoholna', 70, 73),
           ('Beer, wine and spirits', 'alkoholna', 74, 77), ('Meat', 'meso', 15, 28), ('Fish', 'riba', 29, 30), ('Salty snacks', 'slani', None, None),
           ('Baby', 'bebe', 63, 65), ('Baby', 'pelene', None, None), ('Body care', 'licna higijena', 80, 84), ('Cleaning', 'kucna hemija', 79, 79),
           ('Paper and kitchen', 'papirna', 85, 85), ('Pets', 'ljubimce', None, None), ('Frozen', 'smrznuti', None, None),
           ('Fruit and vegetables', 'voce i povrce', 50, 62), ('Bread and pastry', 'hleb', 1, 5)]


def shelf(category):
    """Serbia's official category names and Bulgaria's official group numbers, in one plain list."""
    c = plain(category)
    for name, word, a, b in SHELVES:
        if word in c.replace('slatki konditori', 'slatki') or (c.isdigit() and a and a <= int(c) <= b):
            return name
    return 'Pantry'


def newest(db):
    """Today's list of every shop, with the barcode it carries or the one we matched."""
    db.execute("""CREATE TEMP TABLE last AS SELECT country, chain, max(day) AS day FROM prices GROUP BY ALL""")
    top = dict(db.execute('SELECT country, max(day) FROM last GROUP BY 1').fetchall())
    return db.execute("""SELECT p.country, p.chain, p.item, coalesce(p.barcode, m.barcode) AS code, coalesce(m.how, 'barcode') AS how, m.sure,
               p.name, p.brand, p.category, p.size, p.price, p.promo, p.euro, p.promo_euro, p.stores, p.lowest, p.highest, p.currency, p.vat, p.day::VARCHAR, p.file, p.line
        FROM prices p JOIN last USING (country, chain, day) LEFT JOIN matches m ON p.country = 'BG' AND m.chain = p.chain AND m.item = p.item
        WHERE coalesce(p.barcode, m.barcode) IS NOT NULL AND coalesce(p.euro, p.promo_euro) IS NOT NULL ORDER BY ALL""").fetchall(), top


COLUMNS = ['country', 'chain', 'item', 'code', 'how', 'sure', 'name', 'brand', 'category', 'size', 'price', 'promo', 'euro', 'promo_euro', 'stores', 'lowest',
           'highest', 'currency', 'vat', 'day', 'file', 'line']


def say(amount, unit, pieces):
    if not amount:
        return f'{pieces} pieces' if pieces else ''
    big = amount >= 1000
    text = f'{amount / 1000 if big else amount:g} {dict(g="kg", ml="l")[unit] if big else unit}'
    return f'{text} ({pieces} pieces)' if pieces else text


def nicest(names, brand):
    """The easiest name to read among those the shops use: full words, not capitals, starting with the brand if one does."""
    def ugly(n):
        ws = re.findall(r'[^\W\d_]+\.?', n)
        upper = sum(w.isupper() and len(w) > 2 for w in ws) / max(1, len(ws))
        return (2 * upper + sum(w.endswith('.') for w in ws) + .5 * sum(len(w) < 3 for w in ws) + len(re.findall(r'[-/*()]\d*', n)) * .5
                + abs(len(n) - 32) / 20 - (.7 if brand and plain(n).startswith(plain(brand)) else 0))
    best = re.sub(r'\s+', ' ', min(sorted(set(names)), key=ugly)).strip()
    return re.sub(r'[^\W\d_]{3,}', lambda m: m[0].capitalize(), best) if best.upper() == best or sum(w.isupper() for w in best.split()) > 2 else best


def common(values):
    values = [v for v in values if v]
    return Counter(values).most_common(1)[0][0] if values else None


def judge(offers):
    """Returns (offers to show, price per country, size, None) or (.., why it is held back)."""
    sizes = {}
    for o in offers:
        o['said'] = size(o['name'], o['size'] if o['country'] == 'HR' else '')
    for c in {o['country'] for o in offers}:
        sizes[c] = common([o['said'] for o in offers if o['country'] == c and (o['said'][0] or o['said'][2])]) or (None, None, None)
    for a in sizes:
        for b in sizes:
            # Shops mistype sizes. It only counts when the usual sizes differ and no two shops across the border agree.
            if a < b and same_size(sizes[a], sizes[b]) < 0 and not any(
                    same_size(x['said'], y['said']) > 0 for x in offers if x['country'] == a for y in offers if y['country'] == b):
                return offers, {}, None, 'size'
    middle = statistics.median(o['usual'] for o in offers)
    kept = [o for o in offers if middle / FAR < o['usual'] < middle * FAR]
    by = defaultdict(list)
    for o in kept:
        if o['euro']:
            by[o['country']].append(o['euro'])
    price = {c: statistics.median(v) for c, v in by.items()}
    if len(price) < 2:
        return kept, price, None, 'price' if len({o['country'] for o in kept}) < 2 else 'sale'
    if max(price.values()) / min(price.values()) >= FAR:
        return kept, price, None, 'price'
    return kept, price, common([o['said'] for o in kept if o['said'][0] or o['said'][2]]) or (None, None, None), None


def past(db, codes):
    """Price per product, country and list. A shop that is missing or only shows a sale price
    keeps its last normal price for up to two lists."""
    db.register('codes_in', __import__('pyarrow').table({'code': list(codes)}))
    return db.execute("""
        WITH d AS (SELECT country, day, row_number() OVER (PARTITION BY country ORDER BY day) AS k FROM (SELECT DISTINCT country, day FROM prices)),
             p AS (SELECT p.country, p.chain, coalesce(p.barcode, m.barcode) AS code, k, min(p.euro) AS euro
                   FROM prices p JOIN d USING (country, day) LEFT JOIN matches m ON p.country = 'BG' AND m.chain = p.chain AND m.item = p.item
                   WHERE coalesce(p.barcode, m.barcode) IN (SELECT code FROM codes_in) AND p.euro IS NOT NULL GROUP BY ALL),
             n AS (SELECT *, least(coalesce(lead(k) OVER (PARTITION BY country, chain, code ORDER BY k), k + 1), k + 3) AS until FROM p),
             f AS (SELECT n.country, n.code, n.euro, unnest(range(n.k, n.until)) AS k FROM n)
        SELECT f.code, f.country, d.day::VARCHAR, round(median(f.euro), 3) FROM f JOIN d USING (country, k) WHERE f.euro IS NOT NULL
        GROUP BY ALL ORDER BY 1, 2, 3""").fetchall()


def sources(db, top):
    """How fresh and complete each source is, for the page 'Where the numbers come from'."""
    held = Counter((h['country'], h['chain']) for h in json.loads(HELD.read_text(encoding='utf-8')))
    out = []
    for country, chain, first, last, days, items, coded in db.execute("""SELECT p.country, p.chain, min(p.day)::VARCHAR, max(p.day)::VARCHAR, count(DISTINCT p.day),
            count(*) FILTER (p.day = l.day), count(p.barcode) FILTER (p.day = l.day) FROM prices p JOIN last l USING (country, chain) GROUP BY ALL ORDER BY 1, 2""").fetchall():
        late = (date.fromisoformat(str(top[country])) - date.fromisoformat(last)).days
        out.append((country, NAMES[country, chain], first, last, days, items, coded, held[country, chain], late))
    return out


def link(file):
    raw = RAW / file.split('#')[0]
    return json.loads(raw.with_name(raw.name + '.json').read_text(encoding='utf-8'))


def run():
    t, db, reference = time.time(), connect(), json.loads(REFERENCE.read_text(encoding='utf-8'))
    db.register('prices', scan().to_arrow())
    db.execute(f"CREATE TEMP VIEW matches AS SELECT * FROM '{MATCHES.as_posix()}'" if MATCHES.exists() else
               'CREATE TEMP TABLE matches (chain VARCHAR, item VARCHAR, barcode VARCHAR, how VARCHAR, sure DOUBLE)')
    rows, top = newest(db)
    groups = defaultdict(list)
    for r in rows:
        o = dict(zip(COLUMNS, r))
        o['usual'] = o['euro'] or o['promo_euro']
        groups[o['code']].append(o)
    pay = {c: p['per_minute'] for c, p in reference['pay'].items()}
    products, offers, doubt, pairs = [], [], [], 0
    for code, found in groups.items():
        if len({o['country'] for o in found}) < 2:
            continue
        pairs += 1
        # One shop can list a barcode twice, or two of its items can match one barcode: keep the surest, then the cheapest.
        best = {}
        for o in sorted(found, key=lambda o: (-(o['sure'] or 2), o['usual'])):
            best.setdefault((o['country'], o['chain']), o)
        kept, price, sz, why = judge(list(best.values()))
        if why:
            doubt.append(dict(barcode=code, why=why, offers=[(o['country'], o['chain'], o['name'], round(o['usual'], 2)) for o in best.values()]))
            continue
        kept = [o for o in kept if o['country'] in price]
        brand = common([(o['brand'] or '').strip().title() for o in kept])
        title = nicest([o['name'] for o in kept if o['country'] in ('HR', 'RS')] or [kept[0]['name']], brand)
        category = common([o['category'] for o in kept if o['country'] == 'RS']) or common([o['category'] for o in kept if o['country'] == 'BG'])
        products.append((code, title, brand, say(*sz), shelf(category), *(round(price[c], 3) if c in price else None for c in ('HR', 'RS', 'BG')),
                         len(price), len(kept), ' '.join(dict.fromkeys(plain(' '.join([code, brand or '', *(o['name'] for o in kept)])).split()))))
        offers += [(code, o['country'], NAMES[o['country'], o['chain']], o['name'], o['item'], round(o['euro'], 3) if o['euro'] else None, o['price'], o['promo'], round(o['promo_euro'], 3) if o['promo_euro'] else None,
                    o['currency'], o['stores'], o['lowest'], o['highest'], o['how'], o['sure'], o['day'], o['file'], o['line']) for o in sorted(kept, key=lambda o: o['usual'])]
    if not products or len({o[1] for o in offers}) < 3:
        sys.exit('STOPPED: a country is missing. The app keeps its last good file.')
    if APP.exists():
        before = sqlite3.connect(APP).execute('SELECT count(*) FROM product').fetchone()[0]
        if len(products) < before * .8 and '--force' not in sys.argv:
            sys.exit(f'STOPPED: only {len(products)} products, last time {before}. The app keeps its last good file. Use --force if this is right.')
    history = past(db, [p[0] for p in products])
    DOUBT.write_text(json.dumps(doubt, ensure_ascii=False, indent=0), encoding='utf-8')

    part = APP.with_suffix('.part')
    part.unlink(missing_ok=True)
    out = sqlite3.connect(part)
    out.executescript("""
        CREATE TABLE product (code TEXT PRIMARY KEY, name TEXT, brand TEXT, size TEXT, shelf TEXT, hr REAL, rs REAL, bg REAL, countries INT, shops INT, words TEXT);
        CREATE TABLE offer (code TEXT, country TEXT, shop TEXT, name TEXT, item TEXT, euro REAL, price REAL, promo REAL, promo_euro REAL, currency TEXT, stores INT,
                            lowest REAL, highest REAL, how TEXT, sure REAL, day TEXT, file TEXT, line INT);
        CREATE TABLE past (code TEXT, country TEXT, points TEXT, PRIMARY KEY (code, country)) WITHOUT ROWID;
        CREATE TABLE source (country TEXT, shop TEXT, first TEXT, last TEXT, days INT, items INT, coded INT, held INT, late INT);
        CREATE TABLE file (name TEXT PRIMARY KEY, url TEXT, fetched TEXT, inside TEXT);
        CREATE TABLE about (key TEXT PRIMARY KEY, value TEXT);""")
    out.executemany(f"INSERT INTO product VALUES ({','.join('?' * 11)})", products)
    out.executemany(f"INSERT INTO offer VALUES ({','.join('?' * 18)})", offers)
    lines = defaultdict(list)
    for code, country, day, euro in history:
        lines[code, country].append([day, euro])
    for p in products:  # the last point is the price on the label
        for c, v in zip(('HR', 'RS', 'BG'), p[5:8]):
            if v:
                points = lines[p[0], c]
                points[:] = [q for q in points if q[0] != str(top[c])] + [[str(top[c]), v]]
    out.executemany('INSERT INTO past VALUES (?, ?, ?)', [(*k, json.dumps(v, separators=(',', ':'))) for k, v in lines.items()])
    out.executemany('INSERT INTO source VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)', sources(db, top))
    for f in sorted({o[16] for o in offers}):
        n = link(f)
        out.execute('INSERT INTO file VALUES (?, ?, ?, ?)', (f, n['url'], n['fetched'], n.get('inside') or (f.split('#') + [''])[1]))
    held = Counter(d['why'] for d in doubt)
    checks = json.loads(CHECKED.read_text(encoding='utf-8'))
    check = {k: checks['name'][k] + checks['number'][k] for k in ('checked', 'right', 'wrong', 'unsure')}
    about = dict(pay=reference['pay'], hours=reference['hours'], per_minute=pay, credits=S.CREDITS, rate=rate_on(reference['rsd']['rates'], str(top['RS'])),
                 rate_from=reference['rsd']['url'], days={c: str(d) for c, d in top.items()}, products=len(products), doubt=dict(held), looked_at=pairs, check=check)
    out.executemany('INSERT INTO about VALUES (?, ?)', [(k, json.dumps(v, ensure_ascii=False)) for k, v in about.items()])
    out.executescript('CREATE INDEX offer_code ON offer (code); VACUUM;')
    out.close()
    part.replace(APP)
    print(f'{len(products):,} products published, {len(doubt)} held back {dict(held)}, {APP.stat().st_size / 1e6:.0f} MB, {time.time() - t:.0f} s')


if __name__ == '__main__':
    run()
