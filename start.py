"""Opens Same Product in your browser. Nothing to install, nothing is downloaded: the prices are in app/data.sqlite.

python start.py
"""
import runpy, sys, threading, time, urllib.request, webbrowser
from pathlib import Path

HERE = Path(__file__).resolve().parent
URL = 'http://127.0.0.1:8035'


def up():
    try:
        return urllib.request.urlopen(URL + '/api/state', timeout=3).status == 200
    except OSError:
        return False


def open_page():
    while not up():
        time.sleep(.3)
    print(f'Ready: {URL}  (press Ctrl+C here to stop)', flush=True)
    webbrowser.open(URL)


if __name__ == '__main__':
    if sys.version_info < (3, 11):
        sys.exit('This needs Python 3.11 or newer: https://www.python.org/downloads')
    if up():
        print(f'Already running: {URL}')
        webbrowser.open(URL)
        sys.exit()
    threading.Thread(target=open_page, daemon=True).start()
    sys.path.insert(0, str(HERE))
    try:
        runpy.run_path(str(HERE / 'app.py'), run_name='__main__')
    except KeyboardInterrupt:
        pass
    except OSError as e:
        sys.exit(f'Port 8035 is taken by another program ({e}). Close it and try again.')
