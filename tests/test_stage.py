"""Small made-up files, one per country, with the traps the real ones have."""
import gzip, json

import pytest

from pipeline import stage
from pipeline.adapters import Rejected, bulgaria, croatia, serbia


def gz(path, text):
    path.write_bytes(gzip.compress(text.encode('utf-8')))
    return path.as_posix()


@pytest.fixture
def db():
    stage.TMP.mkdir(parents=True, exist_ok=True)
    return stage.connect()


HR_P = 'product_id,barcode,name,brand,category,unit,quantity\n1,7622210194046,Milka Oreo 100g,Milka,x,kg,100 g\n2,80135463,Nutella 200g,Nutella,x,kg,200 g\n'
HR_C = 'store_id,product_id,price,unit_price,best_price_30,anchor_price,special_price\n'


def test_croatia_does_not_take_a_sale_price_for_the_normal_one(db, tmp_path):
    files = gz(tmp_path / 'p.gz', HR_P), gz(tmp_path / 'c.gz', HR_C + 'a,1,1.39,13.9,1.39,,1.39\na,2,3.69,18,,,\nb,2,3.99,18,,,2.99\n')
    croatia.read(db, files, 'konzum', None)
    assert db.execute('SELECT item, price, promo FROM clean ORDER BY line').fetchall() == [('1', None, 1.39), ('2', 3.69, None), ('2', 3.99, 2.99)]


def test_croatia_refuses_changed_columns(db, tmp_path):
    files = gz(tmp_path / 'p.gz', HR_P), gz(tmp_path / 'c.gz', HR_C.replace('price,unit', 'cost,unit') + 'a,1,1.39,13.9,,,\n')
    with pytest.raises(Rejected, match='columns changed'):
        croatia.read(db, files, 'konzum', None)


def bg_file(tmp_path, rows):
    p = tmp_path / 'bg.csv'
    p.write_text(','.join(f'"{h}"' for h in bulgaria.HEADER) + '\n' + '\n'.join(rows) + '\n', encoding='utf-8')
    return p.as_posix()


def test_bulgaria(db, tmp_path):
    p = bg_file(tmp_path, ['"София","Магазин 1","Шоколад  Милка 100 гр","77","68","2,59",""', '"София","Магазин 2","Шоколад  Милка 100 гр","77","68","2.59","1.99"'])
    bulgaria.read(db, p, 'billa', '2026-12-24')
    assert db.execute('SELECT store, item, price, promo FROM clean ORDER BY line').fetchall() == [('Магазин 1', '77', 2.59, None), ('Магазин 2', '77', 2.59, 1.99)]
    assert db.execute('SELECT name FROM items').fetchone()[0] == 'Шоколад Милка 100 гр'
    assert bulgaria.currency('2025-12-31') == 'BGN' and bulgaria.currency('2026-01-01') == 'EUR'


def test_a_file_that_cannot_be_read_whole_is_refused(db, tmp_path):
    p = bg_file(tmp_path, ['"София","М","Хляб","1","1","1.00",""'] * 50 + ['"broken","line"'] * 20)
    with pytest.raises(Rejected, match='lines could be read'):
        bulgaria.read(db, p, 'billa', '2026-12-24')


def test_serbia_splits_the_months(db, tmp_path):
    row = 'x;Konditori;"MLEKO 1L";"IMLEK";7622210194046;kom;"Maxi";{day};{price};100,00;{sale};;;20;{kind}'
    text = ';'.join(serbia.HEADER) + '\n' + '\n'.join([row.format(day='01-12-2026', price='149,99', sale='', kind='MESEČNI'),
                                                     row.format(day='24-12-2026', price='1.159,99', sale='99,99', kind='VAŽEĆI')]) + '\n'
    p = gz(tmp_path / 's.gz', text)
    days = serbia.days(db, p, '2026-12-25')
    assert set(days) == {'2026-12-01', '2026-12-25'}
    serbia.read(db, p, 'delhaize', days['2026-12-25'])
    assert db.execute('SELECT price, promo FROM clean').fetchall() == [(1159.99, 99.99)]
    serbia.read(db, p, 'delhaize', days['2026-12-01'])
    assert db.execute('SELECT price, promo FROM clean').fetchall() == [(149.99, None)]


def test_daily_keeps_the_usual_price_and_quarantines_bad_files(db, tmp_path, monkeypatch):
    for name in ('STAGE', 'QUARANTINE'):
        monkeypatch.setattr(stage, name, tmp_path / name)
    raw = dict(file='HR/x', url='http://x', fetched='now', sha256='a' * 64)

    def fill(rows):
        def read():
            db.execute('CREATE OR REPLACE TEMP TABLE items AS SELECT i::VARCHAR AS item, NULL AS code, \'Name \' || i AS name, NULL AS brand, NULL AS category, NULL AS size, NULL::DOUBLE AS vat FROM range(30) r(i)')
            db.execute(f'CREATE OR REPLACE TEMP TABLE clean AS {rows}')
        return read
    good = "SELECT i AS line, s AS store, i::VARCHAR AS item, (CASE WHEN s = 'c' THEN 2.5 ELSE 1.99 END)::DOUBLE AS price, NULL::DOUBLE AS promo, NULL::DOUBLE AS unit_price FROM range(30) r(i), (VALUES ('a'), ('b'), ('c')) v(s)"
    assert stage.daily(db, 'HR', 'konzum', '2026-12-24', raw, 'EUR', fill(good))['ok']
    out = tmp_path / 'STAGE/HR/2026-12-24/konzum.parquet'
    assert db.execute(f"SELECT DISTINCT price, lowest, highest, stores FROM '{out.as_posix()}'").fetchall() == [(1.99, 1.99, 2.5, 3)]
    assert stage.daily(db, 'HR', 'konzum', '2026-12-24', raw, 'EUR', None) is None  # nothing changed, nothing is read

    empty = good.replace(' ELSE 1.99 END', ' END')
    report = stage.daily(db, 'HR', 'konzum', '2026-12-24', raw | dict(sha256='b' * 64), 'EUR', fill(empty))
    assert not report['ok'] and 'unusable' in report['error'] and not out.exists()
    assert json.loads(out.with_suffix('.json').read_text(encoding='utf-8'))['why'] == {'no price': 60}
