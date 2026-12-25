"""How sure are we that a shop item and a barcode are the same product? Features of a pair, and a small tree model on top.

Price is left out on purpose: a matcher that likes similar prices would hide exactly the differences this project is about.
"""
import numpy as np
from rapidfuzz import fuzz

from .candidates import spelled
from .names import percents, plain, same_size, size, words

FEATURES = ['vector', 'spelling', 'set', 'sort', 'partial', 'size', 'percent', 'brand_seen', 'brand_missing', 'other_brand',
            'numbers', 'missing_there', 'missing_here', 'vector_gap', 'spelling_gap', 'rank', 'length']


class Query:
    def __init__(self, cat, name):
        self.name, self.text, self.plain = name, spelled(name), f' {plain(name)} '
        self.words, self.size, self.percents = set(words(name)), size(name), percents(name)
        self.numbers = {w for w in self.words if w[0].isdigit()}
        ws = self.text.split()
        grams = {' '.join(ws[i:i + n]) for n in (1, 2, 3) for i in range(len(ws) - n + 1)}
        self.brands = grams & cat.known


def pairs(cat, names, found, stores):
    """Features of every candidate pair. Returns (query row, barcode row, matrix)."""
    (index, vectors), (_, base_s, q_s) = stores
    text = [spelled(n) for _, n in cat.flat]
    where = {}
    for i, n in enumerate(cat.owner):
        where.setdefault(int(n), []).append(i)
    left, right, out, cache = [], [], [], {}
    flat_vec = np.array([index[n] for _, n in cat.flat])
    for qi, name in enumerate(names):
        q, qv = Query(cat, name), vectors[index[name]].astype(np.float32)
        block, qrow = [], q_s.getrow(qi)
        spell = dict(zip(qrow.indices.tolist(), qrow.data.tolist()))
        for ci in found[qi]:
            flats, code = where[ci][:6], cat.codes[ci]
            if ci not in cache:
                cache[ci] = (cat.best_size(code), set().union(*(percents(cat.flat[f][1]) for f in flats)), cat.brands.get(code, set()),
                             set().union(*(text[f].split() for f in flats)))
            sz, pc, brands, cw = cache[ci]
            vec = float((vectors[flat_vec[flats]].astype(np.float32) @ qv).max())
            sp = 0.0
            for f in flats:
                a, b = base_s.indptr[f], base_s.indptr[f + 1]
                sp = max(sp, sum(spell.get(k, 0.0) * d for k, d in zip(base_s.indices[a:b].tolist(), base_s.data[a:b].tolist())))
            nums = {w for w in cw if w[0].isdigit()}
            seen = any(f' {b} ' in q.plain for b in brands)
            block.append([vec, sp, max(fuzz.token_set_ratio(q.text, text[f]) for f in flats), max(fuzz.token_sort_ratio(q.text, text[f]) for f in flats),
                          max(fuzz.partial_ratio(q.text, text[f]) for f in flats), same_size(q.size, sz),
                          (1 if q.percents & pc else -1) if q.percents and pc else 0, seen, bool(brands) and not seen,
                          len([b for b in q.brands if not any(b in text[f] for f in flats) and b not in brands]),
                          len(q.numbers & nums) / len(q.numbers | nums) if q.numbers | nums else 1,
                          len(q.words - cw) / max(1, len(q.words)), len(cw - q.words) / max(1, len(cw))])
            left.append(qi)
            right.append(ci)
        if block:
            m = np.array(block, np.float32)
            order = np.empty(len(m), np.float32)
            order[np.argsort(-m[:, 0])] = np.arange(len(m))
            out.append(np.column_stack([m, m[:, 0].max() - m[:, 0], m[:, 1].max() - m[:, 1], order, np.full(len(m), len(q.words), np.float32)]))
    return np.array(left), np.array(right), np.concatenate(out)
