"""The whole pipeline, one command. Run it every day or once a month; it only does what is new.

python -m pipeline            everything: download, check, history, match, publish
python -m pipeline --offline  the same without downloading
A source that is down is skipped and written down; the app then keeps that country's last good list.
"""
import json, subprocess, sys, time
from datetime import datetime
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
LOG = HERE / 'data' / 'runs.jsonl'
OFFLINE = [
    ('pipeline.stage', [], True),
    ('pipeline.history', [], True),
    ('match.embed', [], False),   # without a graphics card the matches of last time are used
    ('match.apply', [], False),
    ('pipeline.publish', [], True),
]
ONLINE = [('pipeline.fetch', ['HR'], False), ('pipeline.fetch', ['RS'], False), ('pipeline.fetch', ['BG'], False), ('pipeline.reference', [], False)]


def run(steps):
    LOG.parent.mkdir(exist_ok=True)
    started = datetime.now().isoformat(timespec='seconds')
    for module, args, must in steps:
        t = time.time()
        ok = subprocess.run([sys.executable, '-X', 'utf8', '-m', module, *args], cwd=HERE).returncode == 0
        with open(LOG, 'a', encoding='utf-8') as f:
            f.write(json.dumps(dict(run=started, step=' '.join([module, *args]), ok=ok, seconds=round(time.time() - t))) + '\n')
        if not ok:
            print(f'{module} failed' + (': stopped, the app keeps its last good file' if must else ': going on without it'), flush=True)
            if must:
                return 1
    return 0


if __name__ == '__main__':
    sys.exit(run(OFFLINE if '--offline' in sys.argv else ONLINE + OFFLINE))
