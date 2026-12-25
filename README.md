# Same Product

What does exactly the same pack cost in Croatia, Serbia and Bulgaria, in euro and in minutes of average work?

## Open the app
You need Python 3.11 or newer, nothing else.

```
python start.py
```

It opens http://127.0.0.1:8035. The prices are in one file, `app/data.sqlite`, which comes with the zip. If you cloned the repository, that file is not in it: run the pipeline first.

## Get new prices
```
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.txt
.venv\Scripts\python -m pipeline
```
One command: download, check, keep the history, match, publish. Run it as often as you like; it only does what is new. If a source is down, the app keeps that country's last good list.

- The first run downloads about 2 GB and reads about 197 million rows. Expect more than an hour.
- Matching new Bulgarian names needs an NVIDIA card, PyTorch and [Qwen3-Embedding-0.6B](https://huggingface.co/Qwen/Qwen3-Embedding-0.6B) in `models/qwen3-embedding` (1.2 GB). Without them the old matches are used.
- An older day again: `python -m pipeline.fetch BG 2026-03-01`
- Take back the last load: `python -m pipeline.history undo`

## Good to know
- Prices are normal shelf prices with tax. Sale prices are shown but not compared.
- Most Bulgarian lists have no barcodes. Those items are matched by name and size, and only shown when the match is sure: 150 of 160 checked were clearly right, 3 wrong, 7 unclear. An AI model did that check. Each shop row in the app says how it was matched.
- There are no public price lists for Kosovo that I could find.
- The data belongs to its sources. Terms are in [PLAN.md](PLAN.md). The Croatian archive is for non-commercial use.

Tests: `python -m pytest tests`
