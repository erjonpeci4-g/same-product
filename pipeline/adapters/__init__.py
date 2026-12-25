"""One adapter per country format, with per-chain quirks. Each turns a raw file into the same clean columns.

An adapter first checks the file against its contract (columns, amount of rows, share of usable prices).
A file that breaks the contract raises Rejected: it goes to quarantine and the last good data stays.
"""


import gzip


class Rejected(Exception):
    """This file is not what we agreed on. Nothing from it is used."""


def all_read(rows, path, what):
    """Every line of the file must have become a row. Readers can drop lines without a word."""
    opener = gzip.open if str(path).endswith('.gz') else open
    lines, last = 0, b''
    with opener(path, 'rb') as f:
        while block := f.read(1 << 22):
            lines, last = lines + block.count(b'\n'), block[-1:]
    expected = lines - 1 + (last != b'\n')
    if rows < expected * .995:
        raise Rejected(f'{what}: only {rows} of {expected} lines could be read')


# Each adapter fills two tables:
#   clean  line, store, item, price, promo, unit_price     one row per shop and item. `line` leads back to the raw file
#   items  item, code, name, brand, category, size, vat    one row per item


def check_header(got, want, what):
    if [_plain(c) for c in got] != [_plain(c) for c in want]:
        raise Rejected(f'{what}: columns changed. Expected {want}, got {got}')


def _plain(column):
    """Shops write the same column as 'Naziv proizvoda', 'NAZIV_PROIZVODA' or with another kind of dash."""
    swap = str.maketrans('šđčćž', 'sdccz')
    return ''.join(c for c in column.lower().translate(swap) if c.isalnum())


# Numbers come as 1.99, "1,99", " 1.99 " and 1.234,50. Zero and empty both mean "no price".
def number(column):
    c = f"replace(trim({column}), ' ', '')"
    return (f"nullif(try_cast(CASE WHEN {c} LIKE '%.%,%' THEN replace(replace({c}, '.', ''), ',', '.') "
            f"ELSE replace({c}, ',', '.') END AS DOUBLE), 0)")
