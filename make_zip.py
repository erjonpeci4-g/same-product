"""Builds dist/same-product.zip: the app with its ready-made price file, for anyone with Python.

python make_zip.py
"""
import zipfile
from pathlib import Path

HERE = Path(__file__).parent
FILES = ['start.py', 'app.py', 'README.md', 'PLAN.md', 'app/page.html', 'app/data.sqlite', 'match/__init__.py', 'match/names.py',
         *[p.relative_to(HERE).as_posix() for p in sorted((HERE / 'app/fonts').iterdir())]]

out = HERE / 'dist' / 'same-product.zip'
out.parent.mkdir(exist_ok=True)
with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as z:
    for f in FILES:
        z.write(HERE / f, f'same-product/{f}')
print(out, f'{out.stat().st_size / 2**20:.1f} MB')
