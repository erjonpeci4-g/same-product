"""Barcodes: which are real, which are only a shop's own numbers. In SQL and in Python, tested against each other."""


def clean(code, chain=''):
    """The 13-digit barcode that means the same item in every shop, or None.

    'lidl:20123031' style codes (8 digits starting with 0 or 2) are free for any shop to use for its own goods.
    They mean the same item only inside one group, so they carry the group's name.
    """
    c = ''.join((code or '').split())
    if not c.isdigit() or len(c) not in (8, 12, 13, 14):  # a 7-digit shop number passes the check digit 1 time in 10
        return None
    c = c.lstrip('0')
    if not 7 <= len(c) <= 13 or not checked(c):
        return None
    if len(c) <= 8:
        c = c.zfill(8)
        return f'{chain}:{c}' if c[0] in '02' and chain in ('lidl', 'kaufland', 'dm') else None if c[0] in '02' else c.zfill(13)
    c = c.zfill(13)
    return None if c[0] == '2' or c[:2] in ('02', '04') or c.startswith('0000') else c  # in-store and weighed goods


def checked(c):
    c = c.zfill(13)
    return (10 - sum(int(d) * (3 if i % 2 else 1) for i, d in enumerate(c[:12]))) % 10 == int(c[12])


def register(db):
    db.create_function('barcode', clean, ['VARCHAR', 'VARCHAR'], 'VARCHAR', null_handling='special')
