"""Product names in Bulgarian, Croatian and Serbian, brought to one simple form: Latin letters, sizes read out."""
import re

CYRILLIC = dict(zip('абвгдезийклмнопрстуфхцчшъьѝёјљњћђџыэ', ['a', 'b', 'v', 'g', 'd', 'e', 'z', 'i', 'j', 'k', 'l', 'm', 'n', 'o', 'p', 'r', 's', 't', 'u', 'f',
                    'h', 'c', 'c', 's', 'a', '', 'i', 'e', 'j', 'lj', 'nj', 'c', 'dj', 'dz', 'i', 'e'])) | {'ж': 'z', 'щ': 'st', 'ю': 'ju', 'я': 'ja'}
PLAIN = str.maketrans(CYRILLIC | dict(zip('šđčćžäöüéèêëáàâãåíìîïóòôõúùûñçß', ['s', 'dj', 'c', 'c', 'z', *'aoueeeeaaaaaiiiioooouuuncs'])))

UNITS = {'kg': ('g', 1000), 'kgr': ('g', 1000), 'g': ('g', 1), 'gr': ('g', 1), 'grama': ('g', 1), 'dag': ('g', 10), 'dkg': ('g', 10), 'mg': ('g', .001),
         'l': ('ml', 1000), 'lit': ('ml', 1000), 'ltr': ('ml', 1000), 'dl': ('ml', 100), 'cl': ('ml', 10), 'ml': ('ml', 1)}
PIECES = 'kom|komada|kos|br|broja|broj|pcs|pranja|pranje|pr|tableta|tabl|tab|tbl|kapsula|kaps|kesica|vrecica|vr|pak|izpiranija|praneta|pranija|listica|rola|roli'
NUMBER = r'(\d+(?:[.,]\d+)?)'
MEASURE = '|'.join(sorted(UNITS, key=len, reverse=True))
# plain() turns the Cyrillic х into h, so '2х75мл' arrives here as '2h75ml'
MANY = re.compile(rf'(\d+)\s*(?:x|h|\*|×|kom\s*x)\s*{NUMBER}\s*({MEASURE})(?![a-z])')
ONE = re.compile(rf'(?<!\d)(?<!\d[.,]){NUMBER}\s*({MEASURE})(?![a-z])')
COUNT = re.compile(rf'(?<!\d)(?<!\d[.,])(\d+)\s*(?:({PIECES})(?![a-z])|/1(?!\d))')

DRAINED = re.compile(r'\((?:atg|om|oht|oh|ocm|neto ocj\.?)[^)]*\)')  # the weight without the brine, next to the full one
LIDL = re.compile(r'^(\d+[.,]\d+) (g|ml) \(1 ?(kg|l)\)$')  # Lidl Croatia writes 0.2 kg as '0,2 g (1kg)'


def plain(text):
    return re.sub(r'\s+', ' ', (text or '').lower().translate(PLAIN)).strip()


def size(name, extra=''):
    """(total, unit, pieces): '2x200g' -> (400, 'g', 2), 'Sapun 90 g 4 kom' -> (90, 'g', 4). None where the name does not say."""
    for text in (DRAINED.sub(' ', plain(name)), LIDL.sub(r'\1 \3', plain(extra))):
        total = unit = pieces = None
        if m := MANY.search(text):
            unit, times = UNITS[m[3]]
            pieces, total = int(m[1]), int(m[1]) * float(m[2].replace(',', '.')) * times
        elif found := ONE.findall(text):
            amount, u = found[-1]
            unit, times = UNITS[u]
            total = float(amount.replace(',', '.')) * times
        if pieces is None and (c := COUNT.search(text)) and 1 < int(c[1]) <= 500:
            pieces = int(c[1])
        if total or pieces:
            return (round(total, 2) if total else None), unit, pieces
    return None, None, None


def same_size(a, b):
    """1 same, 0 cannot tell, -1 different. 0.99 and 1 litre count as the same; 90 and 100 g do not."""
    (ta, ua, pa), (tb, ub, pb) = a, b
    if ta and tb:
        if {ua, ub} == {'g', 'ml'}:  # ice cream, creams and yogurt are sold by weight here and by volume there
            return 0 if .8 < ta / tb < 1.25 else -1
        if abs(ta - tb) > .015 * max(ta, tb):
            return -1
        return -1 if pa and pb and pa != pb else 1
    if pa and pb:
        return 1 if pa == pb else -1
    return 0


WORD = re.compile(r'[a-z]+|\d+(?:[.,]\d+)?%?')


def words(name):
    """Words without the size, for comparing what the thing is."""
    text = COUNT.sub(' ', ONE.sub(' ', MANY.sub(' ', plain(name))))
    return [w for w in WORD.findall(text) if len(w) > 1 or w.isdigit()]


def percents(name):
    """Fat, cocoa and alcohol: '3,5%' and '3.5 %' are the same number, 1.5% milk and 3.5% milk are not."""
    return {float(x.replace(',', '.')) for x in re.findall(r'(\d+(?:[.,]\d+)?)\s*%', name or '')}
