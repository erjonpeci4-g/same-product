"""Every number must lead back to its line in the raw file. Takes 60 random prices from the app and opens the raw files."""
import csv, gzip, io, random, sqlite3, zipfile
from pathlib import Path

import pytest

from pipeline.publish import APP
from pipeline.stage import RAW

pytestmark = pytest.mark.skipif(not APP.exists() or not RAW.exists(), reason='needs the raw files')
COLUMN = {'HR': (',', 2, 6, 1), 'RS': (';', 8, 10, 4), 'BG': (',', 5, 6, 3)}  # separator, price, sale price, item


def lines(file):
    path, _, inside = file.partition('#')
    if inside:
        with zipfile.ZipFile(RAW / path) as z:
            yield from io.TextIOWrapper(z.open(next(n for n in z.namelist() if n.replace("'", '') == inside)), 'utf-8-sig', errors='replace')
    else:
        with gzip.open(RAW / path, 'rt', encoding='utf-8-sig', errors='replace', newline='\n') as f:
            yield from f


def number(text):
    text = text.strip(' "\r\n')
    return float(text.replace('.', '').replace(',', '.') if ',' in text else text) if text else None


@pytest.mark.parametrize('country', ['HR', 'RS', 'BG'])
def test_price_is_on_its_line(country):
    db = sqlite3.connect(APP)
    files = [f for f, in db.execute('SELECT DISTINCT file FROM offer WHERE country = ? ORDER BY 1', [country])]
    rnd = random.Random(7)
    checked = 0
    for file in rnd.sample(files, min(2 if country == 'HR' else 4, len(files))):
        some = db.execute('SELECT line, item, price, promo FROM offer WHERE file = ? ORDER BY line', [file]).fetchall()
        want = {line: rest for line, *rest in rnd.sample(some, min(20, len(some)))}
        sep, p, s, i = COLUMN[country]
        for n, text in enumerate(lines(file)):  # line 0 is the header
            if n in want:
                item, price, promo = want.pop(n)
                row = next(csv.reader([text], delimiter=sep))
                assert row[i].strip(' "') == item
                assert (number(row[p]) == pytest.approx(price)) if price else number(row[s]) is not None
                checked += 1
            if not want:
                break
        assert not want
    assert checked >= 20
