# Zippto Night Owl – India AI Open, Round 2 (Data Analyst)

Analysis of the night free-delivery launch (16 weeks of orders from 3 Aug 2026, night launched 28 Sep 2026).

## Deliverables
- **Report + CFO memo (page 1):** `report/Zippto_Night_Owl_Report.pdf` (memo alone: `report/CFO_Memo_Zippto_Night_Owl.pdf`)
- **Dashboard (Streamlit):** `dashboard/app.py` – live link: https://zippto-night-owl-bmae6r2fn9utq6l4ql2jl9.streamlit.app/
- **SQL / code:** `sql/`, `src/`; answer table with queries in `outputs/answers.md`

## Run it
```bash
pip install -r requirements.txt
# put the dataset files in data/  (orders.csv, stores.csv, cost_sheet.json, ... – not committed)
python src/clean_data.py            # -> outputs/orders_clean.csv, refunds_clean.csv, cleaning_log.json
python src/run_analysis.py          # runs sql/q*.sql -> outputs/answers.md, answers.json   (the 12 questions)
python src/extended_analysis.py     # data quality, unit economics by band x city, experiment readout, bonus -> outputs/extended_results.json, charts/
python src/build_dashboard_data.py  # -> dashboard/orders_dash.parquet
python src/build_report.py          # -> report/Zippto_Night_Owl_Report.pdf
```

Or run all steps in order with `python run_all.py`, and run the checks with `python -m pytest tests`.

```bash
streamlit run dashboard/app.py
```

## Layout
| Path | Purpose |
|---|---|
| `src/config.py` | paths, launch time, night window, city map, cost sheet |
| `src/clean_data.py` | cleaning pipeline (IST conversion, city fix, dedupe, test removal, refund linking) |
| `src/run_analysis.py` | loads cleaned data into SQLite and runs each question's SQL |
| `sql/qNN_*.sql` | one query per business question (q13 = margin by hour band x city) |
| `src/extended_analysis.py` | M1 data-quality table, M2 unit economics, M4 experiment stats (CIs, randomisation, novelty), bonus (day spill-over, 4-week forecast) |
| `dashboard/` | Streamlit app + slim cleaned data |
| `report/` | PDF report with CFO memo |
| `outputs/answers.md` | answer table with the query behind each answer |

## Answers (since launch = on/after 28 Sep 2026 00:00 IST, delivered & cleaned)
| # | Question | Answer |
|---|---|---|
| 1 | Delivered orders after cleaning (16 wks) | **316,981** |
| 2 | Net GMV by city (rank) | 1 Bengaluru ₹32,123,772 · 2 Mumbai ₹29,164,027 · 3 Gurugram ₹17,017,373 · 4 Hyderabad ₹16,815,853 |
| 3 | Night share of orders | **16.89%** (29,343 / 173,726) |
| 4 | AOV night / day | **₹475.08 / ₹575.30** |
| 5 | On-time % night / day | **80.31% / 66.58%** |
| 6 | Contribution margin per order night / day | **−₹21.52 / +₹97.17** |
| 7 | Most negative night CM per order | **Hyderabad (−₹52.14)**; Gurugram −50.65, Mumbai −9.41, Bengaluru −1.77 |
| 8 | Night repeat rate | **85.72%** (7,687 / 8,968) |
| 9 | Refund rate night / day | **2.72% / 1.81%** |
| 10 | Duplicate rows removed | **3,702** (3,562 orders + 123 refund rows + 17 test rows) |
| 11 | Raw rows with UTC timestamps | **102,224** (all `legacy_pos`, `...Z`) |
| 12 | Night orders per assigned user: free_delivery vs control | **0.7467 vs 0.6501 → +14.86% lift** |

## Cleaning decisions / assumptions
- `legacy_pos` timestamps are UTC (`Z`) → +5:30 for IST. Verified: duplicate pairs (app vs legacy) match exactly after the shift.
- Duplicates = same `order_id` in both source systems; keep the app row. Q10 counts all raw rows removed by this (incl. refund and test rows).
- Dropped 900 test orders (`is_test`, `C_TEST_QA`, `T*` ids) and 8,661 cancelled orders. Refund rows (`<id>-R`) link to the original delivered order; refunds are attributed to the original order's night/day and city.
- City spellings (BLR, Bangalore, Bombay, Gurgaon, Hyd, …) mapped to 4 cities.
- **Contribution margin**: net revenue = 22% × (GMV − discount) + delivery fee; minus rider cost by IST order hour, ₹7 packaging. Night store cost = 16 night-enabled stores × 56 nights (28 Sep–22 Nov, weeks 9–16) × ₹2,300 = ₹2.06M, including empty store-nights, charged to night orders only. Refunds are not netted from CM (the cost sheet formula doesn't mention them).
- Experiment: denominator is all assigned users (including those with zero night orders).

## Takeaways
- Night orders are smaller (−17% AOV), more punctual, refund more, and lose money per order (−₹21.5) because fixed store cost and ₹58 night rider cost outweigh margin; only Bengaluru nears break-even.
- Free delivery lifts night orders per user by ~15%, but each extra order is also loss-making at current costs – scale only with lower fixed cost per store-night (fewer stores in Hyderabad/Gurugram) or higher volume.

## Experiment headline
Free delivery: +14.9% night orders per user (95% CI 10.1–19.9%) but conversion is flat (+0.35pp, p=0.38), margin per night order falls ₹24.7, and the weekly lift decays from 37% (wk 9) to ~0% (wk 16). See the report.

## Ask the data (bonus)
The dashboard's **Ask the data** tab answers plain-English questions and shows the SQL behind every answer (`dashboard/chat.py`).
- **Free mode (default, no API key, no LLM):** a rule-based engine parses the metric (orders, GMV, net GMV, AOV, margin per order, on-time %, refund rate, repeat rate, night share), the split (by city / hour band / hour / week / experiment group / store / night vs day) and filters (city, night/day, band, group, since launch vs all weeks) into a read-only SQL query. Example: "contribution margin per order by city for night orders", "on-time % night vs day", "repeat rate by city".
- **Optional LLM mode:** if an `ANTHROPIC_API_KEY` secret/environment variable is set, Claude writes the SQL instead, which handles any phrasing.
The chat queries the full dataset and ignores the sidebar filters; only a single SELECT is ever executed.
