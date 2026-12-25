"""Names -> meaning, as vectors: Qwen3-Embedding-0.6B on the graphics card. Only names not seen before are computed.

python C:/Users/erjon/Projects/gpu.py same-product .venv/Scripts/python -m match.embed
"""
import sys, time
from pathlib import Path

import duckdb
import numpy as np

HERE = Path(__file__).resolve().parent.parent
MODEL, OUT = HERE / 'models/qwen3-embedding', HERE / 'data/vectors'
STAGE = (HERE / 'data/stage/*/*/*.parquet').as_posix()
DIM = 384  # the model is trained so that the first part of a vector works alone: a third of the size


def names():
    return [n for (n,) in duckdb.connect().execute(f"SELECT DISTINCT name FROM read_parquet('{STAGE}', union_by_name=true) WHERE day >= '2026-12-01' AND name IS NOT NULL ORDER BY 1").fetchall()]


def load():
    """{name: row} and the matrix. Every run adds its own pair of files."""
    index, parts = {}, []
    for p in sorted(OUT.glob('*.names')):
        for n in p.read_text(encoding='utf-8').split('\n'):
            index[n] = len(index)
        parts.append(np.load(p.with_suffix('.npy')))
    return index, np.concatenate(parts) if parts else np.zeros((0, DIM), np.float16)


def run():
    import torch
    from transformers import AutoModel, AutoTokenizer
    OUT.mkdir(parents=True, exist_ok=True)
    index, _ = load()
    todo = sorted((n for n in names() if n not in index and '\n' not in n), key=len)
    print(f'{len(todo):,} new names', flush=True)
    if not todo:
        return
    tok = AutoTokenizer.from_pretrained(MODEL, padding_side='left')
    model = AutoModel.from_pretrained(MODEL, dtype=torch.float16).cuda().eval()
    out, t, batch = np.zeros((len(todo), DIM), np.float16), time.time(), 128
    with torch.inference_mode():
        for i in range(0, len(todo), batch):
            x = tok([n[:160] for n in todo[i:i + batch]], padding=True, truncation=True, max_length=64, return_tensors='pt').to('cuda')
            v = model(**x).last_hidden_state[:, -1, :DIM].float()
            out[i:i + batch] = torch.nn.functional.normalize(v, dim=1).cpu().numpy()
            if i // batch % 100 == 0:
                print(f'{i:,} {time.time() - t:.0f} s', flush=True)
    stem = OUT / time.strftime('%Y%m%d-%H%M%S')
    np.save(stem.with_suffix('.npy'), out)
    stem.with_suffix('.names').write_text('\n'.join(todo), encoding='utf-8')
    print(f'done: {len(todo) / (time.time() - t):.0f} names a second')


if __name__ == '__main__':
    run()
