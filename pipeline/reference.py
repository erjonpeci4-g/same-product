"""Pay and exchange rates, read from the raw official pages. Each number keeps its source.

python -m pipeline.reference
Pay is the average monthly pay BEFORE tax, because that is what all three statistics offices publish the same way.
"""
import json, re
from datetime import date, timedelta

from .fetch import RAW, curl, save

HOURS = 40 * 52 / 12  # paid hours in an average month of full-time work
BGN = 1.95583  # fixed by law until Bulgaria took the euro on 1 January 2026
OUT = RAW.parent / 'reference.json'
PAGES = {
    'HR': ('https://podaci.dzs.hr/2026/hr/121179', 'Croatian Bureau of Statistics', r'bruto plaća po zaposlenome[^.]{0,80} za (\w+ \d{4})\. iznosila je ([\d ]+) eura', 'EUR'),
    'RS': ('https://www.stat.gov.rs/', 'Statistical Office of Serbia', r'Просечна зарада \(бруто\) обрачуната за (\w+ \d{4})\. године износила је ([\d ]+) динара', 'RSD'),
    'BG': ('https://www.nsi.bg/statistical-data/179/570', 'National Statistical Institute of Bulgaria', r'(2026) ГОДИНА\*?\s+Общо\s+\(евро\) Икономически дейности Месеци [IVX ]+Общо((?: \d \d{3})+)', 'EUR'),
}
RATES = 'https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/ert_bil_eur_d?currency=RSD&sinceTimePeriod=2025-05-25'


def text(html):
    html = re.sub(r'<(script|style).*?</\1>|<[^>]+>', ' ', html, flags=re.S)
    return re.sub(r'\s+', ' ', html.replace('&nbsp;', ' ').replace('\xa0', ' '))


def pay(country, page):
    url, office, pattern, currency = PAGES[country]
    m = re.search(pattern, page)
    if not m:
        raise ValueError(f'{office}: the pay figure was not found on {url}. The page has changed')
    month, amount = m.groups()
    if country == 'BG':  # a row of months: take the last one
        months = re.findall(r'\d \d{3}', amount)
        month, amount = f'month {len(months)} of 2026', months[-1]
    return dict(amount=float(amount.replace(' ', '')), currency=currency, month=month, office=office, url=url)


def rates(body):
    d = json.loads(body)
    days = {i: day for day, i in d['dimension']['time']['category']['index'].items()}
    return {days[int(i)]: v for i, v in d['value'].items()}


def rate_on(table, day):
    """The rate of that day, or the last one before it. Eurostat adds dinar rates a month at a time; the dinar moves about 0.1% in that time."""
    d = date.fromisoformat(day)
    for back in range(40):
        if (key := (d - timedelta(days=back)).isoformat()) in table:
            return table[key]
    raise KeyError(f'no exchange rate near {day}')


def run():
    out, today = dict(pay={}, hours=HOURS), date.today().isoformat()
    for country, (url, *_) in PAGES.items():
        body = curl(url, timeout=60)
        out['pay'][country] = pay(country, text(body.decode('utf-8', 'replace'))) | dict(seen=today)
        save(RAW / 'reference' / today / f'pay-{country}.html.gz', body, url)
    body = curl(RATES, timeout=60)
    save(RAW / 'reference' / today / 'rsd.json.gz', body, RATES)
    out['rsd'] = dict(rates=rates(body), url=RATES, office='Eurostat, euro exchange rates')
    for p in out['pay'].values():
        euro = p['amount'] / (rate_on(out['rsd']['rates'], today) if p['currency'] == 'RSD' else 1)
        p |= dict(euro=round(euro, 2), per_minute=euro / HOURS / 60)
        if not 500 < euro < 5000:
            raise ValueError(f'pay of {euro:.0f} euro a month cannot be right: {p}')
    OUT.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding='utf-8')
    print({c: (p['month'], p['euro'], round(p['per_minute'], 4)) for c, p in out['pay'].items()})


if __name__ == '__main__':
    run()
