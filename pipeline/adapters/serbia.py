"""Serbia: one file per trader. It holds the list of the 1st of each month and the current one, for each shop format."""
from . import Rejected, all_read, check_header, number

HEADER = ['KATEGORIJA', 'NAZIV KATEGORIJE', 'Naziv proizvoda', 'Robna marka', 'Barkod proizvoda', 'Jedinica mere',
          'Naziv trgovca - formata', 'Datum cenovnika', 'Redovna cena', 'Cena po jedinici mere', 'Snižena cena',
          'Datum početka sniženja', 'Datum kraja sniženja', 'Stopa PDV', 'VRSTA_CENOVNIKA']
CURRENCY = 'RSD'


def days(db, path, fetched):
    """Which days this file covers: {day: SQL condition}. Today's list counts for the day we downloaded it."""
    header(db, path)
    db.execute(f'CREATE OR REPLACE TEMP TABLE serbia AS SELECT row_number() OVER () AS line, * FROM {source(path)}')
    all_read(db.execute('SELECT count(*) FROM serbia').fetchone()[0], path, 'RS')
    found = db.execute("""SELECT DISTINCT try_strptime(column07, '%d-%m-%Y')::DATE::VARCHAR FROM serbia
                           WHERE upper(column14) LIKE 'MESE%'""").fetchall()
    out = {d: f"upper(column14) LIKE 'MESE%' AND try_strptime(column07, '%d-%m-%Y')::DATE = DATE '{d}'" for (d,) in found if d}
    return out | {fetched: "upper(column14) LIKE 'VA%'"}


def source(path):
    return (f"read_csv('{path}', all_varchar=true, header=false, skip=1, delim=';', quote='', escape='', parallel=false, "
            "null_padding=true, strict_mode=false, columns={" + ', '.join(f"'column{i:02}': 'VARCHAR'" for i in range(15)) + '})')


def header(db, path):
    import gzip
    with gzip.open(path, 'rt', encoding='utf-8-sig', errors='replace') as f:
        check_header(f.readline().strip().split(';'), HEADER, f'RS {path}')


def read(db, path, chain, condition):
    """Uses the table that days() just loaded."""
    db.execute(f"""CREATE OR REPLACE TEMP TABLE clean AS
        SELECT line, trim(column06, ' "') AS store, trim(column04, ' "') AS item, {number('column08')} AS price,
               {number('column10')} AS promo, {number('column09')} AS unit_price
        FROM serbia WHERE {condition}""")
    db.execute(f"""CREATE OR REPLACE TEMP TABLE items AS
        SELECT trim(column04, ' "') AS item, item AS code, arg_min(replace(trim(column02, ' "'), '""', '"'), line) AS name,
               arg_min(nullif(trim(column03, ' "'), ''), line) AS brand, arg_min(column01, line) AS category, arg_min(column05, line) AS size,
               arg_min({number('column13')}, line) AS vat
        FROM serbia WHERE {condition} GROUP BY 1""")
    if not db.execute('SELECT count(*) FROM clean').fetchone()[0]:
        raise Rejected(f'RS {chain}: no rows for {condition}')
