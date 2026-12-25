"""The history table on a small made-up country: what is held back, loading twice, a corrected day, and going back."""
import json

import pytest

from pipeline import history, stage


@pytest.fixture
def lake(tmp_path, monkeypatch):
    monkeypatch.setattr(history, 'STAGE', tmp_path / 'stage')
    monkeypatch.setattr(history, 'LAKE', tmp_path / 'lake')
    monkeypatch.setattr(history, 'HELD', tmp_path / 'q/days.json')
    monkeypatch.setattr(history, 'PERIODS', tmp_path / 'periods.parquet')
    monkeypatch.setattr(history, 'REFERENCE', tmp_path / 'reference.json')
    (tmp_path / 'reference.json').write_text(json.dumps(dict(rsd=dict(rates={f'2026-0{m}-01': 117.0 for m in range(1, 9)}))))
    stage.TMP.mkdir(parents=True, exist_ok=True)
    return tmp_path


def day(root, day, price='1.0 + i / 100', n=100, key='1', copies=1):
    folder = root / 'stage/BG' / day
    folder.mkdir(parents=True, exist_ok=True)
    stage.connect().execute(f"""COPY (SELECT 'BG' AS country, 'billa' AS chain, DATE '{day}' AS day, i::VARCHAR AS item, NULL::VARCHAR AS barcode, 'n' AS name, NULL::VARCHAR AS brand,
        '1' AS category, NULL::VARCHAR AS size, ({price})::DOUBLE AS price, NULL::DOUBLE AS promo, 1.0::DOUBLE AS lowest, 1.0::DOUBLE AS highest, 1 AS stores, NULL::DOUBLE AS unit_price, 20.0::DOUBLE AS vat,
        'EUR' AS currency, i AS line, 'f' AS file FROM range({n}) r(i), range({copies})) TO '{(folder / 'billa.parquet').as_posix()}'""")
    (folder / 'billa.json').write_text(json.dumps(dict(country='BG', chain='billa', day=day, key=key, ok=True)))


def rows():
    return history.scan().to_arrow().num_rows


def held():
    return {h['day']: h['why'] for h in json.loads(history.HELD.read_text(encoding='utf-8'))}


def test_load_twice_correct_and_undo(lake):
    for d in ('2026-01-01', '2026-02-01'):
        day(lake, d)
    assert history.load() == 2 and rows() == 200
    assert history.load() == 0 and rows() == 200           # the same again changes nothing
    day(lake, '2026-02-01', price='1.1 + i / 100', key='2')
    assert history.load() == 1 and rows() == 200           # a corrected day replaces itself
    day(lake, '2026-03-01')
    assert history.load() == 1 and rows() == 300
    history.undo()
    assert rows() == 200
    assert history.load() == 1 and rows() == 300           # and the pipeline finds its way forward again


def test_a_bad_day_is_held_back_and_its_neighbours_are_not(lake):
    for d in ('2026-02-01', '2026-03-01', '2026-04-01', '2026-06-01'):
        day(lake, d)
    day(lake, '2026-01-01', price='1.95583 * (1.0 + i / 100)')   # still in leva
    day(lake, '2026-05-01', n=20)                                # most of the file is missing
    day(lake, '2026-07-01', copies=2)
    history.load()
    assert set(held()) == {'2026-01-01', '2026-05-01', '2026-07-01'}
    assert 'wrong currency' in held()['2026-01-01'] and 'only 20 items' in held()['2026-05-01'] and 'twice' in held()['2026-07-01']
    assert rows() == 400


def test_periods(lake):
    for d, p in (('2026-01-01', 1.0), ('2026-02-01', 1.0), ('2026-03-01', 1.1), ('2026-04-01', 1.0)):
        day(lake, d, price=str(p), n=1)
    history.load()
    assert history.periods() == (4, 3)  # a price that comes back is a new period
