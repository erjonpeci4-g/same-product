import pytest

from match.apply import judge
from match.measure import range95

COUNTS = dict(here={'sokolad': 900, 'pasta': 800, 'kajlaska': 2, 'milka': 90, 'spageti': 200}, there={'cokolada': 9000, 'rakija': 900, 'zadar': 40, 'tjestenina': 3000})


def row(name, *there, how='name', chain='billa', score=.9, gap=.5, vector=.8):
    return dict(name=name, there=list(there), how=how, chain=chain, score=score, gap=gap, vector=vector)


@pytest.mark.parametrize('r,why', [
    (row('ШОКОЛАД МИЛКА ОРЕО 100 ГР', 'Milka Oreo čokolada 100g'), None),
    (row('ШОКОЛАД МИЛКА ОРЕО 90 ГР', 'Milka Oreo čokolada 100g'), 'size'),
    (row('ШОКОЛАД МИЛКА ОРЕО', 'Milka Oreo čokolada 100g'), 'size not stated'),
    (row('МЛЯКО 1.5% 1Л MEGGLE', 'Mlijeko Meggle 3,5% 1 l'), 'percent'),
    (row('Мляко НАН 4 ОПТИПРО 400ГР', 'NAN 1 OPTIPRO 400g'), 'variant'),
    (row('Barilla Пене 500г', 'Barilla mini penne 500 g', 'BARILLA MINI PENE 500g'), 'variant'),
    (row('ВИНО МЕРЛО 0.75Л', 'Vino Merlot 0,75 l'), 'maker unknown'),
    (row('ШОКОЛАД МИЛКА ОРЕО 100 ГР', 'Milka Oreo čokolada 100g', score=.3), 'not sure'),
    (row('Йогурт 400 г', 'Whisky Johnnie Walker', how='number', chain='kaufland', vector=.2), 'number reused'),
])
def test_judge(r, why):
    assert judge(r, COUNTS) == why


def test_range():
    low, high = range95(112, 120)
    assert .87 < low < .88 and .96 < high < .97
