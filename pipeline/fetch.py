"""Downloads the raw files and never changes them. A file that is already here is not downloaded again.

python -m pipeline.fetch HR|RS|BG [date ...]
Each raw file gets a small .json next to it: address, time, size, checksum. A failed source is written down and skipped.
"""
import gzip, hashlib, io, json, subprocess, sys, time, zipfile
from datetime import date, datetime, timedelta
from pathlib import Path

from . import sources as S

RAW = Path(__file__).resolve().parent.parent / 'data' / 'raw'
UA = 'Mozilla/5.0 (compatible; price-research/1.0)'


def curl(url, *extra, timeout=600):
    """curl instead of urllib: it retries, and IPv4 only, because IPv6 hangs on some home networks."""
    r = subprocess.run(['curl', '-4', '-sSfL', '--retry', '3', '--retry-delay', '5', '--connect-timeout', '20',
                        '-m', str(timeout), '-A', UA, *extra, url], capture_output=True)
    if r.returncode:
        raise OSError(r.stderr.decode(errors='replace').strip()[:300])
    return r.stdout


def save(path, body, url, **more):
    """Body first, note last: a file without its note was cut off and is fetched again."""
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_name(path.name + '.part')
    part.write_bytes(body if path.suffix == '.zip' else gzip.compress(body, 3, mtime=0))
    part.replace(path)
    note = dict(url=url, fetched=datetime.now().isoformat(timespec='seconds'), bytes=len(body),
                sha256=hashlib.sha256(body).hexdigest(), **more)
    path.with_name(path.name + '.json').write_text(json.dumps(note, ensure_ascii=False), encoding='utf-8')


def have(path):
    return path.exists() and path.with_name(path.name + '.json').exists()


def failed(country, day, what, error):
    print(f'FAILED {country} {day} {what}: {error}', flush=True)
    RAW.mkdir(parents=True, exist_ok=True)
    with open(RAW / f'failed-{country}.jsonl', 'a', encoding='utf-8') as f:
        f.write(json.dumps(dict(at=datetime.now().isoformat(timespec='seconds'), day=day, what=what, error=str(error))) + '\n')


class RemoteZip(io.RawIOBase):
    """Reads only the needed parts of a zip on the web, so 8 shops cost 100 MB and not the full 380."""

    def __init__(self, url, size):
        self.url, self.size, self.at, self.tail_at = url, size, 0, max(0, size - 400_000)
        self.tail = self.part(self.tail_at, size)

    def part(self, a, b):
        body = curl(self.url, '-r', f'{a}-{b - 1}')
        if len(body) != b - a:
            raise OSError(f'asked for {b - a} bytes, got {len(body)}')
        return body

    seekable = readable = lambda self: True

    def tell(self):
        return self.at

    def seek(self, offset, whence=0):
        self.at = offset + (0, self.at, self.size)[whence]
        return self.at

    def read(self, n=-1):
        a, b = self.at, self.size if n < 0 else min(self.size, self.at + n)
        self.at = b
        return self.tail[a - self.tail_at:b - self.tail_at] if a >= self.tail_at else self.part(a, b) if b > a else b''

    def member(self, info):
        """The whole file in one request, checked against the zip's own checksum."""
        start = info.header_offset
        head = self.part(start, min(self.size, start + info.compress_size + 4096))
        with zipfile.ZipFile(io.BytesIO(head_only(head, info))) as z:
            return z.read(info.filename)


def head_only(head, info):
    """Turns one zip entry into a small zip of its own."""
    import struct, zlib
    name, extra = struct.unpack('<HH', head[26:30])
    data = head[30 + name + extra:30 + name + extra + info.compress_size]
    body = data if info.compress_type == 0 else zlib.decompress(data, -15)
    if zlib.crc32(body) != info.CRC:
        raise OSError(f'{info.filename}: checksum does not match')
    out = io.BytesIO()
    with zipfile.ZipFile(out, 'w') as z:
        z.writestr(info.filename, body)
    return out.getvalue()


def hr(days):
    listed = {a['date']: a for a in json.loads(curl(S.HR_LIST))['archives']}
    for day in days:
        todo = [(c, f) for c in S.HR for f in S.HR_FILES if not have(RAW / 'HR' / day / f'{c}.{f}.gz')]
        if not todo:
            continue
        if day not in listed:
            failed('HR', day, 'archive', 'not in the list')
            continue
        a, t, got = listed[day], time.time(), 0
        try:
            web = RemoteZip(a['url'], a['size'])
            inside = {i.filename: i for i in zipfile.ZipFile(web).infolist()}
        except (OSError, zipfile.BadZipFile) as e:
            failed('HR', day, 'archive', e)
            continue
        for chain, file in todo:
            info = inside.get(f'{chain}/{file}')
            if info is None:
                if file == S.HR_FILES[0]:
                    failed('HR', day, chain, 'this shop is not in the archive')
                continue
            try:
                save(RAW / 'HR' / day / f'{chain}.{file}.gz', web.member(info), a['url'], inside=info.filename, archive_updated=a['updated'])
                got += info.compress_size
            except OSError as e:
                failed('HR', day, info.filename, e)
            time.sleep(1)
        print(f'HR {day}: {got / 1e6:.0f} MB in {time.time() - t:.0f} s', flush=True)


def bg(days):
    for day in days:
        path = RAW / 'BG' / f'{day}.zip'
        if have(path):
            continue
        url, t = S.BG_FILE.format(date=day), time.time()
        try:
            body = curl(url)
            zipfile.ZipFile(io.BytesIO(body)).infolist()
            save(path, body, url)
            print(f'BG {day}: {len(body) / 1e6:.0f} MB in {time.time() - t:.0f} s', flush=True)
        except (OSError, zipfile.BadZipFile) as e:
            failed('BG', day, 'zip', e)
        time.sleep(1)


def rs(days):
    """Serbia has no archive to go back to: each file holds the monthly lists and today's, so today is the only day."""
    day = date.today().isoformat()
    for key, (_, dataset, want) in S.RS.items():
        path = RAW / 'RS' / day / f'{key}.csv.gz'
        if have(path):
            continue
        try:
            d = json.loads(curl(f'https://data.gov.rs/api/1/datasets/{dataset}/'))
            r = next(r for r in d['resources'] if r['format'] == 'csv' and (want == 'csv' or r['title'].startswith(want)))
            body = curl(r['url'])
            save(path, body, r['url'], page=S.RS_PAGE + dataset, publisher=d['organization']['name'], licence=d['license'])
            print(f'RS {key}: {len(body) / 1e6:.1f} MB', flush=True)
        except (OSError, StopIteration, ValueError) as e:
            failed('RS', day, key, repr(e))
        time.sleep(1)


def firsts(start, end):
    """The 1st of every month: the only past days Serbia keeps, so the only fair ones to compare."""
    y, m = map(int, start.split('-')[:2])
    while (d := f'{y}-{m:02}-01') <= end:
        yield d
        y, m = (y, m + 1) if m < 12 else (y + 1, 1)


def wanted(country):
    last = (date.today() - timedelta(days=1)).isoformat()
    return [last, *reversed(list(firsts({'HR': '2025-06', 'BG': '2025-11', 'RS': last[:7]}[country], last)))]


if __name__ == '__main__':
    country, *days = sys.argv[1:]
    {'HR': hr, 'BG': bg, 'RS': rs}[country](days or wanted(country))
