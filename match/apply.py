"""Gives Bulgarian items without a barcode the barcode of the same product, but only when we are sure.

python C:/Users/erjon/Projects/gpu.py same-product <python> -m match.apply    best guess for every new name, on the graphics card
python -m match.apply decide                                                   only the rules again, a few seconds
Writes data/candidates.parquet (the best guess for every item) and data/matches.parquet (the sure ones, used by the app).
"""
import json, sys, time
from collections import Counter

import pyarrow as pa
import pyarrow.parquet as pq
from rapidfuzz import fuzz

from .embed import HERE
from .names import percents, plain, same_size, size, words

RULES = json.loads((HERE / 'match' / 'rules.json').read_text(encoding='utf-8'))
GUESS, COUNTS, OUT = HERE / 'data/candidates.parquet', HERE / 'data/word_counts.json', HERE / 'data/matches.parquet'


def group_number(chain, item):
    """dm uses one number everywhere. Kaufland and Lidl reuse numbers, so there it only opens the door and the name must agree."""
    return chain in ('dm', 'lidl') or (chain == 'kaufland' and len(item) == 8 and item.startswith('20'))


def guess():
    import lightgbm as lgb

    from .candidates import SAME_NUMBER, Catalogue, rows, search
    from .score import FEATURES, pairs
    from .train import OUT as MODEL, top
    t, data = time.time(), rows()
    cat = Catalogue(data, 'BG')
    place = {c: i for i, c in enumerate(cat.codes)}
    items = [(chain, item, name) for country, chain, item, code, name, _, _ in data if country == 'BG' and not code and name]
    names = sorted({n for *_, n in items})
    at = {n: i for i, n in enumerate(names)}
    counts = dict(here=Counter(w for n in names for w in set(words(n))), there=Counter(w for ns in cat.names.values() for w in set(words(' '.join(ns)))))
    COUNTS.write_text(json.dumps(counts), encoding='utf-8')
    found, *stores = search(cat, names)
    print(f'{len(names):,} names searched, {time.time() - t:.0f} s', flush=True)
    numbered = {}
    for chain, item, name in items:
        if chain in SAME_NUMBER and group_number(chain, item):
            for code in cat.numbers.get((chain, item.lstrip('0')), ()):
                numbered.setdefault((chain, item), set()).add(place[code])
                found[at[name]].setdefault(place[code], [])
    left, right, m = pairs(cat, names, found, stores)
    score = lgb.Booster(model_file=str(MODEL)).predict(m, num_threads=4)
    best = top(left, right, score)
    vector = FEATURES.index('vector')
    of = {(int(l), int(r)): (float(s), float(f[vector])) for l, r, s, f in zip(left, right, score, m)}
    out = []
    for chain, item, name in items:
        q = at[name]
        if q in best:
            r, s, gap = best[q]
            out.append((chain, item, name, cat.codes[r], 'name', s, gap, of[q, r][1], cat.names[cat.codes[r]]))
        for n in numbered.get((chain, item), ()):
            out.append((chain, item, name, cat.codes[n], 'number', *((of[q, n][0], 1.0, of[q, n][1])), cat.names[cat.codes[n]]))
    pq.write_table(pa.table(dict(zip(['chain', 'item', 'name', 'barcode', 'how', 'score', 'gap', 'vector', 'there'], map(list, zip(*out))))), GUESS, compression='zstd')
    print(f'{len(items):,} items, {time.time() - t:.0f} s', flush=True)


def close(a, b):
    """'protiv' and 'prot' or 'orhideja' and 'orhidea' are the same word here: shops shorten and misspell."""
    return a.startswith(b[:4]) or b.startswith(a[:4]) or fuzz.ratio(a, b) >= 70


def odd_word(name, there, counts):
    """A rare word that only one side has is mostly another brand or flavour: 'Kajlashka' brandy is not 'Zadar' brandy."""
    mine, theirs = [w for w in words(name) if len(w) > 3 and w.isalpha()], [set(words(n)) for n in there]
    every = set().union(*theirs)
    for w in mine:
        if counts['here'].get(w, 0) <= RULES['rare_here'] and not any(close(w, x) for x in every if len(x) > 2):
            return w
    known = words(name)
    for x in every:
        if len(x) > 3 and x.isalpha() and sum(x in t for t in theirs) * 2 > len(theirs) and counts['there'].get(x, 0) <= RULES['rare_there'] \
                and not any(close(x, w) for w in known if len(w) > 2):
            return x
    return None


def judge(row, counts):
    """None when we are sure it is the same product, else the reason why not."""
    name, there = row['name'], row['there']
    sizes = [size(n) for n in there]
    said = [s for s in sizes if s[0] or s[2]]
    usual = max(set(said), key=said.count) if said else (None, None, None)
    if same_size(size(name), usual) < 0:
        return 'size'
    fat = set().union(*map(percents, there))
    if percents(name) and fat and not percents(name) & fat:
        return 'percent'
    if row['how'] == 'number':
        return None if row['vector'] >= RULES['number'][row['chain']] else 'number reused'
    if same_size(size(name), usual) == 0:  # 'Milka Oreo' without grams could be any of three packs
        return 'size not stated'
    if row['score'] < RULES['score'] or row['gap'] < RULES['gap']:
        return 'not sure'
    return 'odd word' if odd_word(name, there, counts) else None


def decide():
    counts, best, why = json.loads(COUNTS.read_text(encoding='utf-8')), {}, Counter()
    items = set()
    for row in pq.read_table(GUESS).to_pylist():
        items.add((row['chain'], row['item']))
        reason = judge(row, counts)
        why[row['how'], reason] += 1
        key = row['chain'], row['item']
        if reason is None and (key not in best or (row['how'] == 'number', row['score']) > (best[key]['how'] == 'number', best[key]['score'])):
            best[key] = row
    rows = [dict(chain=r['chain'], item=r['item'], barcode=r['barcode'], how=r['how'], sure=r['score']) for r in best.values()]
    pq.write_table(pa.Table.from_pylist(rows), OUT, compression='zstd')
    print(f'{len(items):,} items without a barcode, {len(rows):,} matched for sure', dict(Counter(r['how'] for r in rows)))
    print({f'{h}: {w or "sure"}': n for (h, w), n in why.most_common()})
    return best


if __name__ == '__main__':
    if sys.argv[1:] != ['decide']:
        guess()
    decide()
