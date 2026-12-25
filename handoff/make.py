"""Writes handoff/demo.json from the app's own file. Run: python handoff/make.py"""
import csv, json, random, sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import sqlite3

import app

about = app.about()
rnd = random.Random(2026)
with sqlite3.connect(HERE.parent / 'app/data.sqlite') as db:
    codes = sorted(c for c, in db.execute('SELECT code FROM product'))
    three = sorted(c for c, in db.execute('SELECT code FROM product WHERE countries = 3'))
labels = list(csv.DictReader(open(HERE.parent / 'match/labels.csv', encoding='utf-8')))


def short(code):
    p = app.product(code)
    return {k: p[k] for k in ('code', 'name', 'size', 'shelf', 'hr', 'rs', 'bg', 'shops')}


out = dict(
    note='Real results of the app. Prices are normal shelf prices in euro with tax, the middle chain of each country. The match checks were written by an AI model, not a person.',
    days=about['days'], pay_per_month_euro={k: v['euro'] for k, v in about['pay'].items()}, products=about['products'], finding=about['finding'], held_back=about['doubt'],
    examples=[app.product(c) for c in ('7622210194046', '5449000054227', '8076800195057', '7614500010013')],
    random_products=[short(c) for c in rnd.sample(codes, 20)], random_in_three_countries=[short(c) for c in rnd.sample(three, 20)],
    matching=json.loads((HERE.parent / 'match/measured.json').read_text(encoding='utf-8')),
    match_sample=rnd.sample(labels, 25), match_mistakes=[r for r in labels if r['verdict'].startswith('wrong')])
(HERE / 'demo.json').write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')
print('demo.json', (HERE / 'demo.json').stat().st_size // 1024, 'KB')
