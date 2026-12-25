"""Teaches the matcher with barcodes that two countries share, and measures it on barcodes it has never seen.

python C:/Users/erjon/Projects/gpu.py same-product <python> -m match.train
Lessons:  Serbian names -> Croatian barcodes, and half of the Bulgarian items that carry a real barcode.
Test:     the other half of those Bulgarian items. Their barcode is hidden from the matcher and only used to mark it.
"""
import json, time, zlib

import lightgbm as lgb
import numpy as np

from .candidates import Catalogue, rows, search
from .embed import HERE
from .score import FEATURES, pairs

OUT = HERE / 'match' / 'model.txt'
RESULT = HERE / 'match' / 'result.json'


def half(code):
    """Splits by barcode, the same way every time, so one product is never in both halves."""
    return 'test' if zlib.crc32(code.encode()) % 2 else 'dev'


def bulgarian(all_rows):
    """One name per barcode: these small shops write the code of the product as their own item number."""
    seen = {}
    for country, _, _, code, name, _, _ in all_rows:
        if country == 'BG' and code and name:
            seen.setdefault(code, name)
    return seen


def top(left, right, score):
    """The best barcode for each item, and how far ahead of the second it is."""
    best = {}
    for l, r, s in sorted(zip(left.tolist(), right.tolist(), score.tolist()), key=lambda x: -x[2]):
        best.setdefault(l, []).append((s, r))
    return {l: (v[0][1], v[0][0], v[0][0] - (v[1][0] if len(v) > 1 else 0)) for l, v in best.items()}


def curve(choice, truth, cat):
    """Precision and recall when only the surest answers are given. Truth: barcode, or None when it is not in the catalogue."""
    ranked = sorted(((s, truth[q] == cat.codes[r]) for q, (r, s, _) in choice.items()), reverse=True)
    right, can, out = 0, sum(t is not None for t in truth), []
    for n, (s, ok) in enumerate(ranked, 1):
        right += ok
        out.append((s, right / n, right / can, n))
    return out


def at(points, precision):
    """The most answers we can give while staying at this precision."""
    good = [p for p in points if p[1] >= precision and p[3] >= 10]
    return max(good, key=lambda p: p[2]) if good else (None, 0, 0, 0)


def run():
    t, data = time.time(), rows()
    rng = np.random.default_rng(0)
    full, croatian = Catalogue(data, 'BG'), Catalogue([r for r in data if r[0] == 'HR'], 'RS')
    bg = bulgarian(data)
    test_codes = {c for c in bg if half(c) == 'test'}

    serbian = {}
    for country, _, _, code, name, _, _ in data:
        if country == 'RS' and code in croatian.names and code not in test_codes and name:
            serbian.setdefault(code, name)
    keep = rng.permutation(sorted(serbian))[:9000]
    X, y, w, groups = [], [], [], []
    for cat, codes, names, weight in ((croatian, list(keep), [serbian[c] for c in keep], 1.0),
                                      (full, [c for c in bg if half(c) == 'dev' and c in full.names], None, 4.0)):
        names = names or [bg[c] for c in codes]
        found, *stores = search(cat, names)
        left, right, m = pairs(cat, names, found, stores)
        label = np.array([codes[l] == cat.codes[r] for l, r in zip(left, right)])
        print(f'{len(names):,} lessons, right barcode among the candidates for {label.sum() / len(names):.1%}, {time.time() - t:.0f} s', flush=True)
        X.append(m); y.append(label); w.append(np.full(len(m), weight)); groups.append(left + 1_000_000 * len(groups))
    X, y, w, groups = map(np.concatenate, (X, y, w, groups))
    fold = groups % 5
    settings = dict(objective='binary', learning_rate=.05, num_leaves=31, min_child_samples=40, feature_fraction=.8, bagging_fraction=.8, bagging_freq=1, verbose=-1, num_threads=4, seed=0)
    train = lgb.Dataset(X[fold > 0], y[fold > 0], weight=w[fold > 0], feature_name=FEATURES)
    model = lgb.train(settings, train, 600, valid_sets=[lgb.Dataset(X[fold == 0], y[fold == 0], weight=w[fold == 0])], callbacks=[lgb.early_stopping(40, verbose=False)])
    model.save_model(OUT)
    print(dict(sorted(zip(FEATURES, model.feature_importance('gain').round().astype(int).tolist()), key=lambda x: -x[1])))

    result = {}
    for part in ('dev', 'test'):
        codes = [c for c in bg if half(c) == part]
        names, truth = [bg[c] for c in codes], [c if c in full.names else None for c in codes]
        found, *stores = search(full, names)
        left, right, m = pairs(full, names, found, stores)
        ways = dict(spelling=m[:, FEATURES.index('spelling')], vector=m[:, FEATURES.index('vector')], model=model.predict(m))
        r = dict(items=len(codes), in_catalogue=sum(t is not None for t in truth))
        for way, score in ways.items():
            choice = top(left, right, score)
            points = curve(choice, truth, full)
            r[way] = dict(first_is_right=sum(truth[q] is not None and truth[q] == full.codes[c] for q, (c, _, _) in choice.items()) / r['in_catalogue'],
                          recall_at_90=at(points, .9)[2], recall_at_80=at(points, .8)[2], score_at_90=at(points, .9)[0], score_at_80=at(points, .8)[0])
        result[part] = r
        if part == 'dev':
            choice = top(left, right, ways['model'])
            with open(HERE / 'data/dev_look.txt', 'w', encoding='utf-8') as f:
                for q, (c, s, gap) in sorted(choice.items(), key=lambda x: -x[1][1]):
                    mark = 'RIGHT' if truth[q] == full.codes[c] else 'other' if truth[q] else 'new'
                    f.write(f'{s:.3f} {gap:.3f} {mark} | {names[q]} | {full.names[full.codes[c]][:3]} | {full.names.get(codes[q], "")[:2]}\n')
    RESULT.write_text(json.dumps(result, indent=1), encoding='utf-8')
    print(json.dumps(result, indent=1), f'{time.time() - t:.0f} s')


if __name__ == '__main__':
    run()
