"""For each Bulgarian shop item: which Croatian or Serbian barcodes could be the same product?

Three ways to find candidates: meaning (vectors), spelling (shared letter groups), and the number big groups give an item
in every country. The numbers cannot be trusted alone: Kaufland's 00106402 is a yogurt in Bulgaria and a whisky in Croatia.
"""
from collections import defaultdict

import duckdb
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer

from .embed import STAGE, load
from .names import plain, size, words

SAME_NUMBER = {'dm', 'kaufland', 'lidl'}
GENERIC = {'nn', 'sb', 'za', 'od', 'sa', 'so', 'na', 'do', 'ot', 'pri', 'bez', 'vid', 'ks', 'vp', 'mp', 'rf', 'nd', 'akcija', 'pvc', 'pet', 'rfz', 'vac', 'vak'}


def rows(day_from='2026-12-01'):
    """The newest name of every item since that day."""
    return duckdb.connect().execute(f"""SELECT country, chain, item, barcode, name, brand, size FROM read_parquet('{STAGE}', union_by_name=true)
        WHERE day >= '{day_from}' QUALIFY row_number() OVER (PARTITION BY country, chain, item ORDER BY day DESC) = 1 ORDER BY 1, 2, 3""").fetchall()


class Catalogue:
    """Every barcode sold in Croatia or Serbia, with all the names the shops give it."""

    def __init__(self, all_rows, skip_country='BG'):
        self.names, self.brands, self.sizes, self.numbers = defaultdict(list), defaultdict(set), defaultdict(list), defaultdict(set)
        for country, chain, item, code, name, brand, extra in all_rows:
            if country == skip_country or not code or not name:
                continue
            if name not in self.names[code]:
                self.names[code].append(name)
            if brand and len(plain(brand)) > 1:
                self.brands[code].add(plain(brand))
            self.sizes[code].append(size(name, extra if country == 'HR' else ''))
            if chain in SAME_NUMBER:
                self.numbers[chain, item.lstrip('0')].add(code)
        self.codes = list(self.names)
        self.flat = [(i, n) for i, c in enumerate(self.codes) for n in self.names[c]]
        self.owner = np.array([i for i, _ in self.flat])
        known = {b for bs in self.brands.values() for b in bs}
        self.known = {b for b in known if len(b) > 2 and b not in GENERIC and not b.isdigit()}

    def best_size(self, code):
        """What most shops say. Shops that say nothing do not vote."""
        said = [s for s in self.sizes[code] if s[0] or s[2]]
        return max(set(said), key=said.count) if said else (None, None, None)


def spelled(name):
    return ' '.join(words(name))


def search(cat, queries, k=20, block=512):
    """The k nearest catalogue names by vector and by spelling. Returns {query row: {barcode row: (vector, spelling)}}."""
    import torch
    index, vectors = load()
    dev = 'cuda' if torch.cuda.is_available() else 'cpu'
    base = torch.tensor(vectors[[index[n] for _, n in cat.flat]], device=dev, dtype=torch.float16 if dev == 'cuda' else torch.float32)
    q = torch.tensor(vectors[[index[n] for n in queries]], device=dev, dtype=base.dtype)
    tf = TfidfVectorizer(analyzer='char_wb', ngram_range=(2, 4), min_df=2, sublinear_tf=True, dtype=np.float32)
    base_s = tf.fit_transform([spelled(n) for _, n in cat.flat])
    q_s = tf.transform([spelled(n) for n in queries])
    out = []
    for i in range(0, len(queries), block):
        near = (q[i:i + block] @ base.T).topk(k * 3, dim=1).indices.cpu().numpy()
        close = q_s[i:i + block] @ base_s.T
        for j in range(near.shape[0]):
            row = close.getrow(j)
            keep = np.argpartition(-row.data, 2 * k)[:2 * k] if row.nnz > 2 * k else np.arange(row.nnz)
            top = row.indices[keep[np.argsort(-row.data[keep])]]
            found = {}
            for flat in np.concatenate([near[j], top]):
                found.setdefault(int(cat.owner[flat]), []).append(int(flat))
                if len(found) >= 2 * k:
                    break
            out.append(found)
    return out, (index, vectors), (tf, base_s, q_s)
