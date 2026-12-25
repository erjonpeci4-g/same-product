"""Product names and sizes from Open Food Facts and Open Beauty Facts, a second opinion next to what the shops write.

python -m pipeline.facts
100 barcodes per question, 10 questions a minute as their rules ask. Answers are kept, so only new barcodes are asked for.
Their data is under the Open Database Licence (ODbL): the app keeps it in a table of its own and names the source.
"""
import json, sqlite3, time
from datetime import datetime

from .fetch import RAW, curl
from .publish import APP

SITES = ('https://world.openfoodfacts.org', 'https://world.openbeautyfacts.org')
KEEP = RAW / 'facts'
BODY = {'Body care', 'Cleaning', 'Paper and kitchen'}


def known():
    out = {}
    for p in sorted(KEEP.glob('*.json')):
        d = json.loads(p.read_text(encoding='utf-8'))
        for code in d['asked']:
            out.setdefault(code, None)
        for x in d['answer']['products']:
            out[x['code'].zfill(13)] = x | dict(site=d['site'])
    return out


def run():
    KEEP.mkdir(parents=True, exist_ok=True)
    have = known()
    todo = {0: [], 1: []}
    for code, shelf in sqlite3.connect(APP).execute('SELECT code, shelf FROM product ORDER BY shops DESC'):
        if code not in have and ':' not in code:
            todo[shelf in BODY].append(code)
    for which, codes in todo.items():
        for i in range(0, len(codes), 100):
            part = codes[i:i + 100]
            asked = ','.join(c.lstrip('0').zfill(8) if len(c.lstrip('0')) <= 8 else c for c in part)
            try:
                body = curl(f'{SITES[which]}/api/v2/search?code={asked}&fields=code,product_name,quantity,brands&page_size=100', timeout=90)
                note = dict(site=SITES[which], at=datetime.now().isoformat(timespec='seconds'), asked=part, answer=json.loads(body))
                (KEEP / f'{time.time_ns()}.json').write_text(json.dumps(note, ensure_ascii=False), encoding='utf-8')
            except (OSError, ValueError) as e:
                print('skipped 100 barcodes:', str(e)[:120], flush=True)
            time.sleep(6.5)
    have = known()
    print(f'{len(have):,} barcodes asked, {sum(v is not None for v in have.values()):,} known')


if __name__ == '__main__':
    run()
