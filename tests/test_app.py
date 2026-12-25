"""The app's own answers, on the file it ships with."""
import pytest

import app

pytestmark = pytest.mark.skipif(not app.DATA.exists(), reason='needs app/data.sqlite')


def test_examples_are_strong():
    for code in ('7622210194046', '8076800195057', '7614500010013', '5449000054227'):
        p = app.product(code)
        assert p['hr'] and p['rs'] and p['shops'] >= 10
        assert all(o['url'].startswith('http') and o['day'] for o in p['offers'])


def test_search_in_any_alphabet():
    a, b = app.search('milka oreo'), app.search('милка орео')
    assert a and {p['code'] for p in a} == {p['code'] for p in b}
    assert app.search('7622210194046')[0]['name']
    assert app.search("'; DROP TABLE product") == [] and app.search('') == []


def test_unknown_product():
    assert app.product('123') is None


def test_label_is_the_last_point_of_the_line():
    for g in app.gaps('', 'HR'):
        p = app.product(g['code'])
        for c in ('HR', 'RS'):
            assert p['past'][c][-1][1] == pytest.approx(p[c.lower()], abs=.001)


def test_middle_price_comes_from_the_shops_shown():
    import statistics
    p = app.product('7622210194046')
    for c in ('HR', 'RS', 'BG'):
        assert statistics.median(o['euro'] for o in p['offers'] if o['country'] == c and o['euro']) == pytest.approx(p[c.lower()], abs=.001)
