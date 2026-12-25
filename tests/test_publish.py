from pipeline.publish import judge, nicest, shelf


def offer(country, name, euro, promo=None, chain='x'):
    return dict(country=country, chain=chain, name=name, size='', euro=euro, promo_euro=promo, usual=euro or promo)


def test_judge():
    a, b = offer('HR', 'Milka 100g', 2.0), offer('RS', 'Milka 100 g', 1.5)
    kept, price, size, why = judge([a, b])
    assert price == {'HR': 2.0, 'RS': 1.5} and size[0] == 100 and why is None
    assert judge([a, offer('RS', 'Milka 90 g', 1.5)])[3] == 'size'
    assert judge([a, offer('RS', 'Milka 100 g', 9.0)])[3] == 'price'          # a tray next to a single pack
    assert judge([a, offer('RS', 'Milka 100 g', None, 1.0)])[3] == 'sale'     # one country only shows a sale price


def test_one_odd_shop_does_not_move_the_price():
    kept, price, *_ = judge([offer('HR', 'Pivo 0,5 l', p) for p in (1.0, 1.1, 24.0)] + [offer('RS', 'Pivo 0.5l', .9)])
    assert round(price['HR'], 2) == 1.05 and len(kept) == 3


def test_a_sale_price_does_not_count():
    _, price, *_ = judge([offer('HR', 'Pivo 0,5 l', 1.2), offer('HR', 'Pivo 0,5 l', None, .6), offer('RS', 'Pivo 0.5l', .9)])
    assert price['HR'] == 1.2


def test_names():
    assert nicest(['ČOKOLADA MLIJ. 100 g TOBLERONE', 'Toblerone mliječna čokolada 100 g'], 'Toblerone').startswith('Toblerone')
    assert shelf('Bezalkoholna pića') == 'Coffee, tea and soft drinks' and shelf('75') == 'Beer, wine and spirits'
