# Same Product: for the portfolio and the video

**One line:** Shows what exactly the same pack costs in supermarkets in Croatia, Serbia and Bulgaria, in euro and in minutes of work, and how that changed.

**Three numbers**
1. **197 million shop prices, one command.** Official daily price lists of 39 chains, read and checked on one laptop in 18 minutes.
2. **150 of 160 matches clearly right.** Most Bulgarian lists have no barcodes, so items are matched by name and size. Random check on names kept apart: 3 wrong, 7 unclear. Closest spelling alone: 50 of 61. Say with it: an AI model did the check, and only 5% of those items pass.
3. **2% became 4%.** The checks found that the Croatian archive writes sale prices as normal prices for 11% of items. Fixing that changed the main result.

**The finding to share:** The same product costs about the same in Croatia and Serbia: the typical one is 4% dearer in Croatia. At average pay it takes 50% longer to earn in Serbia.
Limits: 14,582 products, 24 and 25 December 2026, each counted once, half of them body care; pay before tax. It does not say why.

**Built with:** Python, DuckDB, Apache Iceberg, Arrow, Qwen3-Embedding-0.6B, LightGBM, SQLite.

**Download:** `dist/same-product.zip` (made by `python make_zip.py`), ZIPSIZE MB. First start downloads nothing; needs Python 3.11.

**Must be credited:** the shops' price lists through cijene.dev, data.gov.rs and kolkostruva.bg; the three statistics offices; Eurostat.

**Before putting the data online:** cijene.dev allows non-commercial use only and Kolko struva states no licence. Ask both first, or show only screenshots and a few examples.

**Don't say:** that one country is cheaper to live in; that shops cheat; that it covers Kosovo (no public price lists found); that it is the first of its kind.
