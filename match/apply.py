"""Gives Bulgarian items without a barcode the barcode of the same product, but only when we are sure.

python C:/Users/erjon/Projects/gpu.py same-product <python> -m match.apply
Writes data/matches.parquet (the sure ones, used by the app) and data/candidates.parquet (the best guess for every item).
"""
import json, time

import lightgbm as lgb
import pyarrow as pa
import pyarrow.parquet as pq

from .candidates import SAME_NUMBER, Catalogue, rows, search
from .embed import HERE
from .names import percents, same_size, size
from .score import FEATURES, pairs
from .train import OUT as MODEL, top

RULES = json.loads((HERE / 'match' / 'rules.json').read_text(encoding='utf-8'))


def group_number(chain, item):
    """dm uses one number everywhere. Kaufland and Lidl reuse numbers, so there it only opens the door and the name must agree."""
    return chain == 'dm' or chain == 'lidl' or (chain == 'kaufland' and len(item) == 8 and item.startswith('20'))


def run():
    t, data = time.time(), rows()
    cat = Catalogue(data, 'BG')
    place = {c: i for i, c in enumerate(cat.codes)}
    items = [(chain, item, name) for country, chain, item, code, name, _, _ in data if country == 'BG' and not code and name]
    names = [n for *_, n in items]
    found, *stores = search(cat, names)
    numbered = {}
    for q, (chain, item, _) in enumerate(items):
        if chain in SAME_NUMBER and group_number(chain, item):
            for code in cat.numbers.get((chain, item.lstrip('0')), ()):
                numbered.setdefault(q, set()).add(place[code])
                found[q].setdefault(place[code], [])
    left, right, m = pairs(cat, names, found, stores)
    score = lgb.Booster(model_file=str(MODEL)).predict(m, num_threads=4)
    best = top(left, right, score)
    of = {(int(l), int(r)): (float(s), f) for l, r, s, f in zip(left, right, score, m)}
    out = []
    for q, (chain, item, name) in enumerate(items):
        if q not in best:
            continue
        r, s, gap = best[q]
        how, row = 'name', None
        for n in numbered.get(q, ()):  # the group's own number beats the best guess by name
            sn, f = of[q, n]
            need = RULES['number'][chain]
            if f[FEATURES.index('size')] >= 0 and f[FEATURES.index('vector')] >= need and (how == 'name' or sn > s):
                r, s, gap, how = n, sn, 1.0, 'number'
        code = cat.codes[r]
        clash = same_size(size(name), cat.best_size(code)) < 0
        there = set().union(*(percents(n) for n in cat.names[code]))
        clash = clash or bool(percents(name) and there and not percents(name) & there)
        # By name alone both must state the size: 'Milka Oreo' without grams could be any of three packs.
        sized = same_size(size(name), cat.best_size(code)) > 0
        sure = not clash and (how == 'number' or (sized and s >= RULES['score'] and gap >= RULES['gap']))
        out.append((chain, item, code, how, s, gap, name, ' | '.join(cat.names[code][:3]), sure))
    table = pa.table(dict(zip(['chain', 'item', 'barcode', 'how', 'sure', 'gap', 'name', 'there', 'ok'], map(list, zip(*out)))))
    pq.write_table(table, HERE / 'data/candidates.parquet', compression='zstd')
    good = table.filter(table['ok'])
    pq.write_table(good.select(['chain', 'item', 'barcode', 'how', 'sure']), HERE / 'data/matches.parquet', compression='zstd')
    print(f'{len(items):,} items without a barcode, {good.num_rows:,} matched for sure '
          f'({sum(h == "number" for h in good["how"].to_pylist())} by group number), {time.time() - t:.0f} s')


if __name__ == '__main__':
    run()
