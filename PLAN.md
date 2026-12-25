# Same Product: plan, decisions, results

**Goal.** A shopper or journalist picks a product and sees what exactly the same pack costs in Croatia, Serbia and Bulgaria, in euro and in minutes of average work, and how that changed.
**Niche.** The price tools I found compare shops inside one country. This one compares the same barcode across borders.

## Steps
1. Find sources and read their terms. Done.
2. Pipeline: download, check, quarantine, history. Done.
3. Matching Bulgarian items, which have no barcodes. Done.
4. App, tests, zip, handoff. Done.

## Results
**How much:** 196.9 million shop prices in 482 daily lists become 4.2 million daily prices per chain, kept as 1.25 million price periods. The app shows 15,033 products sold in at least two of the three countries, 380 of them in all three.

**The finding.** 14,582 products are sold in Croatia and Serbia. The typical one costs 4.1% more in Croatia (range 3.9 to 4.5%), but at average pay before tax it takes 50% longer to earn in Serbia, and longer for 96% of the products.
Limits: every product counts the same, whatever people buy; half of them are body care, because dm sells in both; own brands and loose food are missing; one day, 24 and 25 December 2026; pay before tax. In products sold by 3 or more chains in both countries, Croatia is 9.6% dearer. This says nothing about why.

**Matching the Bulgarian lists** (24,710 items without a barcode; 1,276 matched for sure, 5%):
| | Checked | Clearly right | Wrong | Could not tell | Share right, range |
|---|---|---|---|---|---|
| Matched by name, trained model and rules | 120 | 112 | 3 | 5 | 93%, 87 to 97% |
| Matched by a chain's own number | 40 | 38 | 0 | 2 | 95%, 84 to 99% |
| Baseline: closest spelling and same size, equally many matches | 61 | 50 | 8 | 3 | 82%, 70 to 90% |

- Labels are in `match/labels.csv` and `match/labels_baseline.csv`. **An AI model wrote them from the names, not a person with the packs in hand**, and it knew which method each came from. The two ranges overlap a little.
- The checked names were random, from the half of all names never looked at while setting the rules. The rules were frozen first and scored once. The mistakes found were then taken out of the app, and one more seen later (a rosehip tea without a maker) led to one more rule. The table was not scored again.
- Being sure costs a lot: 95% of these items are not shown. Many have no size in the name.
- A second test hid real barcodes of Bulgarian items (168 with an answer): the right barcode came first for 42% with the trained model, 33% by spelling, 24% by the language model alone. These are low because one product often has several barcodes.

**Pack sizes:** for 3,052 products Open Food Facts or Open Beauty Facts also gives a size. 96% agree.

**Run time on one laptop:** reading all files 18 minutes, history under 1 minute, app file half a minute, matching all Bulgarian names 21 minutes on an RTX 4050.

## Sources and terms (read December 2026)
| What | Source | Terms | What we use |
|---|---|---|---|
| Croatia | Daily price lists that shops must publish (decision NN 75/2025, then Pravilnik NN 132/2026, which says automated collection must be possible). History from the [cijene.dev archive](https://cijene.dev/archive/) | Archive free without an account for non-commercial use. Its code is AGPL and was not copied | 8 chains, 20 dates, 1.7 GB |
| Serbia | [data.gov.rs](https://data.gov.rs), one file per trader (Sl. glasnik RS 76/2026 and 98/2026) | [Serbian open data licence](https://data.gov.rs/terms): free, also commercially; name source, address and download date | 11 traders, 5 dates, 21 MB packed |
| Bulgaria | [Kolko struva](https://kolkostruva.bg/opendata), one zip a day | Called open data and robots.txt allows it, but the site has no licence, only "all rights reserved" | 20 chains, 15 dates, 314 MB |
| Pay | [DZS](https://podaci.dzs.hr/2026/hr/121179), [stat.gov.rs](https://www.stat.gov.rs/), [NSI](https://www.nsi.bg/statistical-data/179/570) | Official statistics, source named | Average monthly pay before tax |
| Exchange rate | Eurostat `ert_bil_eur_d`; leva at the fixed 1.95583 | Free reuse with source | Dinar to euro |
| Size check | [Open Food Facts](https://world.openfoodfacts.org), [Open Beauty Facts](https://world.openbeautyfacts.org) | ODbL. Only used for a check, not in the app | 14,921 barcodes asked, 5,886 known |
| Model | Qwen3-Embedding-0.6B | Apache 2.0 | 1.19 GB, 384 numbers per name |
| Fonts | Barlow and Barlow Condensed | SIL Open Font License | in `app/fonts` |

**Before anyone makes this public or earns money with it:** ask cijene.dev and the Bulgarian commission. The first allows non-commercial use, the second states no licence.

**No data.** I found no public shop price files for Kosovo, Montenegro or Slovenia. North Macedonia makes shops publish prices, but I found no barcode or common format. Greece and Hungary run price sites, but I could not confirm that their data may be collected. Albania started a price page in October 2026; I could not confirm its terms.

**Tools that exist.** Croatia: Usporedi cijene, Košarica, UsporediMe, index.hr/cijene, Nabava.net, Disscount, cijene-app. Serbia: the national price platform. Bulgaria: murrou-cell/kolkostruva, Kr1sko/koshnica. cart-compare discusses other countries in its issue 18. All those I found stay inside one country; there may be others.

## Decisions
- **The normal shelf price, with tax.** Sale prices are shown next to it but never compared.
- **One price per chain** is the one most of its shops ask, so it is a real price with a real line in a real file. One price per country is the middle chain.
- **The 1st of each month plus the newest list.** Serbia only keeps the 1st, so these are the only fair days to compare.
- **Barcodes of 8, 12, 13 or 14 digits with a correct check digit.** Shops' own numbers (starting with 2, 02, 04) are dropped, or kept inside one group (Lidl, Kaufland, dm).
- **Price is not used for matching.** A matcher that likes similar prices would hide the differences we look for.
- **DuckDB and Apache Iceberg, no Spark.** One laptop reads 197 million rows with 2 GB of memory per process. Spark would add work and no speed here.
- **Average pay before tax**, because all three offices publish it the same way. Pay after tax would be fairer, but I did not find it published alike.
- **Tax rates** are not compared: I only have them from the files for Serbia.
- **Left out:** in Serbia Metro (wholesale), Podunavlje (file on a private drive) and Lilly.

## Problems the checks caught
1. **Croatian sale prices posing as normal ones.** The archive writes the sale price into the normal price column too: about 36,000 of 318,000 items on 24 December, 11%. The normal price is now empty there. This moved the main result: Croatia went from 2% to 4% dearer than Serbia.
2. **Billa Bulgaria, seven monthly lists** hold 52 to 215 items instead of about 1,486. The March one, which I opened, has a pharmacy's prices in it.
3. **Leva instead of euro** on 1 January 2026 in Bravo, Janet and Supermarket 24-7: every price 1.96 times too high.
4. **T Market, 1 December 2025:** 17,908 of 23,642 rows without a price.
5. **DuckDB's CSV reader silently dropped up to 97% of the rows** of some Bulgarian files. Bulgaria is read with Arrow now, and every reader must account for each line of the file.
