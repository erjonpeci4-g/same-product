"""How often is a 'sure' match right? Counts match/labels.csv, a random sample from names that were never used to set the rules.

python -m match.measure
The labels were written by a language model reading both names, not by a person with the packs in hand.
"""
import csv, json

from .embed import HERE


def range95(right, n):
    """Wilson's range: where the true share most likely lies, given this few checks."""
    p, z = right / n, 1.96
    mid, half = (p + z * z / 2 / n) / (1 + z * z / n), z * (p * (1 - p) / n + z * z / 4 / n / n) ** .5 / (1 + z * z / n)
    return mid - half, mid + half


def run():
    out = {}
    for file in ('labels.csv', 'labels_baseline.csv'):
        path = HERE / 'match' / file
        if path.exists():
            rows = list(csv.DictReader(open(path, encoding='utf-8')))
            for how in dict.fromkeys(r['how'] for r in rows):
                v = [r['verdict'].split(':')[0] for r in rows if r['how'] == how]
                low, high = range95(v.count('right'), len(v))
                out[how] = dict(checked=len(v), right=v.count('right'), unsure=v.count('unsure'), wrong=v.count('wrong'), share_right=round(v.count('right') / len(v), 3), low=round(low, 3), high=round(high, 3))
    (HERE / 'match' / 'measured.json').write_text(json.dumps(out, indent=1), encoding='utf-8')
    print(json.dumps(out, indent=1))


if __name__ == '__main__':
    run()
