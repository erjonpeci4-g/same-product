import pytest

from pipeline import barcode
from pipeline.stage import connect

CASES = [
    ('7622210194046', '', '7622210194046'),        # a normal barcode
    ('07622210194046', '', '7622210194046'),       # the 14-digit way to write it
    (' 7622210194046 ', '', '7622210194046'),
    ('7622210194047', '', None),                   # wrong check digit
    ('80135463', '', '0000080135463'),             # short barcode of a small pack
    ('20123031', 'lidl', 'lidl:20123031'),         # a shop's own number: only means something inside the group
    ('20123031', 'konzum', None),
    ('2100000000005', '', None),                   # weighed in the shop
    ('1234567', '', None),                         # a 7-digit shop number, not a barcode
    ('', '', None), (None, '', None), ('abc', '', None),
]


@pytest.mark.parametrize('raw,chain,want', CASES)
def test_clean(raw, chain, want):
    assert barcode.clean(raw, chain) == want


def test_sql_gives_the_same_answer():
    db = connect()
    for raw, chain, want in CASES:
        assert db.execute('SELECT barcode(?::VARCHAR, ?::VARCHAR)', [raw, chain]).fetchone()[0] == want
