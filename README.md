# Zippto Night Owl: are late-night orders making or losing money?

Analysis for the India AI Open Round 2 (Data Analyst, Gen AI). Question: does midnight-to-4 AM delivery make or lose money, and did the free-delivery experiment help?

## Headline findings
- Night orders lose about Rs 24 each after all costs (day orders earn about Rs 95). The main cause is the fixed night store cost spread over too few orders.
- Free night delivery raised night orders per user by about 15%, but cut contribution per user, and the lift faded to about 0% by week 8 (novelty effect).

## Files
| File | What it does |
|---|---|
| `01_clean.py` | Cleans orders (test rows, UTC vs IST, city spellings, duplicates, refunds) and writes `data_clean/cleaning_log.csv` |
| `02_unit_economics.py` | Contribution margin per order by hour band and city |
| `03_experiment.py` | Free night delivery vs control: randomisation checks, effects with CIs, weekly novelty check |
| `04_answers.py` | The 12 business questions, each answered by a SQL query |
| `app.py` | Streamlit dashboard (filters: city, hour band, week, experiment group) |
| `data_clean/` | Cleaned and derived data, cleaning log, experiment results |
| `report/` | Final report with the CFO memo |

Files are added in stages, so some may appear in later commits.

## How to run
1. Download the dataset from the brief and put the raw files in `data_raw/`.
2. `python 01_clean.py && python 02_unit_economics.py && python 03_experiment.py && python 04_answers.py`
3. `pip install -r requirements.txt && streamlit run app.py`

## Key assumptions
- `legacy_pos` timestamps are UTC (add 5h30m to get IST). Night = 00:00-03:59 IST.
- Net revenue = 22% x (GMV - discount - refunded GMV) + delivery fee, as in `cost_sheet.json`. The waived fee is already 0 in the data, so it is not counted again.
- Night store cost (Rs 2,300 per night-enabled store per night) is spread over that store-night's delivered orders.
- Margin and AOV use delivered orders only. Cancelled orders are excluded.
