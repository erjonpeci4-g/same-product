import pytest

from match.names import percents, plain, same_size, size


@pytest.mark.parametrize('name,want', [
    ('Milka Oreo 100 g', (100, 'g', None)), ('МЛЯКО ПРЯСНО 3% 1Л', (1000, 'ml', None)), ('Mleko 2x200g', (400, 'g', 2)), ('ПАСТА 2Х75МЛ', (150, 'ml', 2)),
    ('Sapun 90 g 4 kom', (90, 'g', 4)), ('Pivo 5% 0,5 l limenka', (500, 'ml', None)), ('Kapi PRIŠ.15mL', (15, 'ml', None)),
    ('Vino 0.75L', (750, 'ml', None)), ('Kruh', (None, None, None)), ('Pampers vel. 4 52kom', (None, None, 52)),
])
def test_size(name, want):
    assert size(name) == want


def test_same_size():
    assert same_size(size('Milka 100g'), size('Милка 100 гр')) == 1
    assert same_size(size('Milka 100g'), size('Milka 90g')) == -1       # packs that shrank are not the same product
    assert same_size(size('Milka 100g'), size('Milka')) == 0
    assert same_size(size('Sapun 90 g 4 kom'), size('Sapun 90 g 2 kom')) == -1


def test_letters():
    assert plain('Шоколад МИЛКА') == 'sokolad milka'
    assert plain('Čokolada ĐUĐA') == 'cokolada djudja'
    assert percents('mleko 2,8% mm') == {2.8}
