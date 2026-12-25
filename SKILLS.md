# Skills shown, where they are, and what each one changed

| Skill | Where | Measured effect |
|---|---|---|
| Reading three countries' messy files into one table | `pipeline/adapters/`, `pipeline/stage.py` | 196.9 million rows in 18 minutes with DuckDB and Arrow. Every line is accounted for; that check found a reader that silently dropped up to 97% of some files |
| Data tests that stop bad data | `pipeline/history.py` (contract, quarantine) | 19 daily lists held back, among them leva sent as euro (1.96 times too high) and a list with another shop's prices in it |
| Finding out what a column really means | `pipeline/adapters/croatia.py` | The archive puts sale prices in the normal price column for 11% of items. Fixing it moved the main result from 2% to 4% |
| Price history in Apache Iceberg, partitioned, with undo | `pipeline/history.py` | 4.2 million daily prices kept as 1.25 million periods (30%). Loading a day twice changes nothing; one command takes a load back |
| Barcode checking | `pipeline/barcode.py` | Shops' own numbers never meet a real barcode by accident |
| Matching names across alphabets: Qwen3 embeddings, spelling, and a small trained model (LightGBM) learned from shared barcodes | `match/candidates.py`, `match/score.py`, `match/train.py` | Right barcode first: 42% against 33% by spelling, on 168 hidden barcodes |
| Rules that say no: size, percent, flavour, kind, unknown maker | `match/apply.py`, `match/rules.json` | With the model: 112 of 120 clearly right (93%, range 87 to 97) against 50 of 61 (82%, 70 to 90) for closest spelling with the same size. 5% of the items pass |
| Every number can be traced | `pipeline/publish.py`, `tests/test_trace.py` | The test takes random prices from the app and finds them in the named row of the named file |
| Checking against someone else's data | `pipeline/facts.py` | Pack sizes agree with Open Food Facts and Open Beauty Facts for 96% of 3,052 products |
| One command, safe to repeat | `pipeline/__main__.py` | A source that is down is skipped; the app keeps its last good list |

## Tried and dropped
- **The language model alone.** It was worse than plain spelling (24% against 33%), so it is one signal among several.
- **DuckDB for the Bulgarian files.** It lost rows.
- **Spark.** One laptop is enough here.
- **Price as a hint for matching.** It would hide the differences the app is about.
