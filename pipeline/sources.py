"""Every source: where it is, which shops we take from it, and on what terms."""

SODL = ('Serbian open data licence', 'https://data.gov.rs/terms')
RS_PAGE = 'https://data.gov.rs/sr/datasets/'

# Croatia. Shops must publish daily files and allow automated collection (NN 75/2025, NN 132/2026).
# cijene.dev keeps the past: shops themselves only have to keep files for a few weeks.
HR_LIST = 'https://api.cijene.dev/v0/list'
HR = {'konzum': 'Konzum', 'spar': 'Spar', 'plodine': 'Plodine', 'tommy': 'Tommy', 'ktc': 'KTC',
      'lidl': 'Lidl', 'kaufland': 'Kaufland', 'dm': 'dm'}
HR_FILES = ('products.csv', 'prices.csv')

# Serbia. One file per trader on the open data portal: the list of every 1st of the month, plus the current one.
RS = {
    'delhaize': ('Maxi', '68f203a18b8ba3a1d826fa77', 'csv'),
    'idea': ('Idea, Mercator, Roda', '68f61c62dc53a8c8410427f1', 'cene_proizvoda_idea_marketi'),
    'lidl': ('Lidl', '68f61917f9daecc02d803b84', 'cene_proizvoda_lidl'),
    'lidl_ean': ('Lidl', '68f61917f9daecc02d803b84', 'EAN'),
    'univerexport': ('Univerexport', '6a995df0dd81fa516823b4d2', 'csv'),
    'gomex': ('Gomex', '68f76ce9f9a700f329626af1', 'csv'),
    'aman': ('Aman', '68f5fbaf18e768ba3e8ccc41', 'csv'),
    'medius': ('Medius', '68f1e9c9bf0b963346b3ec67', 'csv'),
    'europrom': ('Europrom', '68f0ba5a5bd9994ca7303f3a', 'csv'),
    'veropoulos': ('Super Vero', '68f0d59ff413b4011f0f9e12', 'csv'),
    'fortuna': ('Fortuna', '68f0d21516cc6e3ab2f67feb', 'csv'),
    'dm': ('dm', '6a9582c4651dee3015336a5c', 'csv'),
}

# Bulgaria. One zip a day with one CSV per chain, matched here by company number, which does not change.
BG_FILE = 'https://kolkostruva.bg/opendata_files/{date}.zip'
BG = {
    '130007884': ('billa', 'Billa'), '131129282': ('kaufland', 'Kaufland'), '131071587': ('lidl', 'Lidl'),
    '200150888': ('dm', 'dm'), '206255903': ('fantastico', 'Fantastico'), '202420609': ('cba', 'CBA'),
    '131324923': ('tmarket', 'T Market'), '207064349': ('minimart', 'Minimart'), '201035329': ('lilly', 'Lilly'),
    '117650936': ('paconi', 'Paconi'), '123587860': ('cbs', 'CBS Market'), '121127450': ('dar', 'Dar'),
    '030466961': ('kome', 'Kome'), '127585839': ('bulmag', 'BulMag'), '131016929': ('hitmax', 'HIT-MAX'),
    '102827804': ('janet', 'Janet'), '204096886': ('janet_hyper', 'Hypermarket Janet'),
    '206525940': ('market247', 'Supermarket 24-7'), '122044801': ('bravo', 'Bravo'), '204786976': ('ebag', 'eBag'),
}
# These four small chains use the real barcode as their shop code. The others use numbers of their own.
BG_BARCODES = {'market247', 'bravo', 'janet', 'janet_hyper'}

CREDITS = {
    'HR': dict(name='Price lists of the shops, kept by cijene.dev', url='https://cijene.dev/archive/',
               terms='Shop files are public by decision NN 75/2025 and NN 132/2026. The cijene.dev archive is free for non-commercial use.'),
    'RS': dict(name='Open data portal of Serbia, price lists of the shops', url='https://data.gov.rs',
               terms='Serbian open data licence: free to use, name the source, its address and the download date.'),
    'BG': dict(name='Kolko struva, Bulgarian Commission for Consumer Protection', url='https://kolkostruva.bg/opendata',
               terms='Published as open data. The site states no licence, only a general "all rights reserved" line.'),
}
