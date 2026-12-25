"""The app: one page and a small read-only API over app/data.sqlite. Python's own library only, nothing to install.

python app.py   ->  http://127.0.0.1:8035
"""
import json, sqlite3, sys
from functools import lru_cache
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from match.names import plain

HERE = Path(__file__).resolve().parent
DATA, PORT = HERE / 'app' / 'data.sqlite', 8035
CARD = 'code, name, brand, size, shelf, hr, rs, bg, countries, shops'
TYPES = {'.ttf': 'font/ttf', '.html': 'text/html; charset=utf-8'}


def ask(sql, *args):
    db = sqlite3.connect(f'file:{DATA.as_posix()}?mode=ro', uri=True)
    db.row_factory = sqlite3.Row
    try:
        return [dict(r) for r in db.execute(sql, args)]
    finally:
        db.close()


@lru_cache(1)
def about():
    out = {r['key']: json.loads(r['value']) for r in ask('SELECT * FROM about')}
    both = [(r['hr'], r['rs']) for r in ask('SELECT hr, rs FROM product p WHERE hr AND rs')]
    work = sorted((b / out['per_minute']['RS']) / (a / out['per_minute']['HR']) for a, b in both)
    price = sorted(a / b for a, b in both)
    out['finding'] = dict(products=len(both), price=price[len(price) // 2], work=work[len(work) // 2])
    out['shelves'] = [r['shelf'] for r in ask('SELECT shelf, count(*) n FROM product GROUP BY 1 ORDER BY n DESC')]
    return out


def search(q):
    """Every word must be somewhere in the names the shops use, in any of the three languages. Letters like š and ш do not matter."""
    words = [w for w in plain(q).split() if w][:8]
    if not words:
        return []
    where = ' AND '.join(['words LIKE ?'] * len(words))
    return ask(f'SELECT {CARD} FROM product WHERE {where} ORDER BY countries DESC, shops DESC, name LIMIT 40', *(f'%{w}%' for w in words))


def product(code):
    found = ask(f'SELECT {CARD} FROM product WHERE code = ?', code)
    if not found:
        return None
    offers = ask('''SELECT o.*, f.url, f.fetched, f.inside FROM offer o LEFT JOIN file f ON f.name = o.file WHERE code = ? ORDER BY country, coalesce(euro, promo_euro)''', code)
    past = {r['country']: json.loads(r['points']) for r in ask('SELECT country, points FROM past WHERE code = ?', code)}
    return found[0] | dict(offers=offers, past=past)


def gaps(shelf, dear):
    """The widest gaps between Croatia and Serbia. Only goods that at least three shops in both countries sell, so one odd price cannot win."""
    a, b = ('hr', 'rs') if dear != 'RS' else ('rs', 'hr')
    return ask(f'''SELECT {', '.join('p.' + c for c in CARD.split(', '))} FROM product p WHERE hr AND rs AND {a} > {b} AND (? = '' OR shelf = ?)
        AND (SELECT count(*) FROM offer o WHERE o.code = p.code AND country = 'HR' AND euro) >= 3 AND (SELECT count(*) FROM offer o WHERE o.code = p.code AND country = 'RS' AND euro) >= 3
        ORDER BY {a} / {b} DESC LIMIT 12''', shelf, shelf)


class Page(BaseHTTPRequestHandler):
    def do_GET(self):
        url = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(url.query).items()}
        routes = {'/api/state': lambda: {'ok': True}, '/api/about': about, '/api/search': lambda: search(q.get('q', '')),
                  '/api/product': lambda: product(q.get('code', '')), '/api/gaps': lambda: gaps(q.get('shelf', ''), q.get('dear', 'HR')),
                  '/api/sources': lambda: ask('SELECT * FROM source ORDER BY country DESC, shop')}
        if url.path in routes:
            body = routes[url.path]()
            return self.reply(404 if body is None else 200, json.dumps(body, ensure_ascii=False).encode(), 'application/json; charset=utf-8')
        file = HERE / 'app' / ('page.html' if url.path == '/' else url.path.lstrip('/'))
        if file.suffix in TYPES and file.is_file() and (HERE / 'app') in file.resolve().parents:
            return self.reply(200, file.read_bytes(), TYPES[file.suffix])
        self.reply(404, b'Not found', 'text/plain')

    def reply(self, code, body, kind):
        self.send_response(code)
        self.send_header('Content-Type', kind)
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *_):
        pass


if __name__ == '__main__':
    if not DATA.exists():
        sys.exit('app/data.sqlite is missing. Run: python -m pipeline')
    print(f'http://127.0.0.1:{PORT}', flush=True)
    ThreadingHTTPServer(('127.0.0.1', PORT), Page).serve_forever()
