# Weekly Sales Report Automation

**Drop a messy raw sales export into a folder, run one command, and get a cleaned dataset, a data-quality log, five charts and a formatted Excel report, in a new dated folder every time.**

Built with Python (pandas, matplotlib, XlsxWriter). The data in this repo is **synthetic**: generated to look like a real company's messy sales export.

![Excel report summary](docs/images/excel_summary.png)

---

## The problem

Every week, an analyst gets a raw sales export and spends hours doing the same things by hand: fixing dates and typos, removing duplicates, rebuilding the same KPIs, redrawing the same charts, and pasting everything into a report. It is slow, easy to get wrong, and hard to reproduce.

This project automates that whole routine and keeps an audit trail, so every number in the report can be traced back to the original raw file.

## What it does

```mermaid
flowchart LR
    A["data/inbox<br/>drop a .zip or folder"] --> B["ingest.py<br/>validate + archive"]
    B --> C[("data/archive<br/>raw data, untouched,<br/>date-stamped")]
    B --> D["clean.py<br/>fix + log + reject"]
    D --> E["kpis.py<br/>weekly KPIs"]
    E --> F["charts.py<br/>5 PNG charts"]
    F --> G["report.py<br/>Excel report"]
    D & E & F & G --> H["runs/DATE_weekly_sales/<br/>everything from this run"]
```

1. **Ingest**: takes the newest upload from `data/inbox` (zip, folder or single CSV), checks all required files are present, and saves an untouched, date-stamped copy in `data/archive`.
2. **Clean**: fixes data problems, rejects rows it cannot trust, and writes a data-quality log of every change.
3. **KPIs**: revenue, profit, margin, orders, return and cancellation rates, target attainment by region, top products and reps, week-over-week change.
4. **Charts**: five charts, drawn consistently.
5. **Excel report**: seven sheets (Summary, Trend, Regions, Products & Reps, Monthly, Data Quality, Clean Data), with auto-written key insights.

Each run gets its own folder, so previous reports are never overwritten:

```
runs/2026-12-07_weekly_sales/
├── clean_data/   sales_clean.csv, products_clean.csv, weekly_targets_clean.csv
├── reports/      2026-12-07_weekly_sales_report.xlsx, kpi_tables/
├── charts/       five PNG charts
├── logs/         data_quality_log.csv, rejected_rows.csv
├── ml/           (reserved for forecasting, next step)
└── run_summary.json
```

## Sample output

A full example run is in [`sample_run/`](sample_run/). Headline KPIs for the week of 23 to 29 Nov 2026:

| Metric | This week | Last week | Change |
|---|---:|---:|---:|
| Net revenue | $21,518 | $26,125 | -17.6% |
| Profit | $7,843 | $9,883 | -20.6% |
| Profit margin | 36.5% | 37.8% | -1.4 pp |
| Return rate | 5.2% | 10.0% | -4.8 pp |
| Target attainment | 90.0% | 113.1% | -23.1 pp |

| Weekly revenue vs target | Regions vs target |
|---|---|
| ![Weekly trend](docs/images/01_weekly_revenue_vs_target.png) | ![Regions](docs/images/02_region_vs_target.png) |

![Target attainment heatmap](docs/images/05_attainment_heatmap.png)

## Data quality: what gets fixed

The raw orders file (9,180 rows) is deliberately messy. After cleaning, **8,958 rows** remain, **42** are rejected, and every fix is logged.

| Problem found | Rows | What the pipeline does |
|---|---:|---|
| Exact duplicate orders | 180 | Removed, first copy kept |
| Dates in 4 different formats | 1,837 | Converted to `YYYY-MM-DD` |
| Region typos (case, spaces) | 563 | Standardised |
| Region missing | 261 | Filled from the sales rep's region |
| Status spelled inconsistently | 255 | Standardised (e.g. `COMPLETE` to `Completed`) |
| Discount stored as 0.10 instead of 10 | 100 | Multiplied by 100 |
| Negative quantity | 84 | Converted to positive (assumed sign error) |
| Missing unit price | 183 | Filled with the product's list price |
| Missing customer ID | 109 | Set to `UNKNOWN` |
| Quantity outliers (> 100 units) | 42 | **Rejected**, saved in `rejected_rows.csv` |

## Design decisions

- **Raw data is never modified.** Every upload is archived with the date and time in its name. Reports can always be rebuilt from the archive.
- **One folder per run.** Clean data, reports, charts and logs from a run live together, which makes runs easy to share, compare or delete.
- **Fail safely.** If any step fails, the run folder and the new archive are removed and the upload stays in the inbox, so nothing is left half-finished.
- **Rejected, not silently dropped.** Rows the pipeline cannot trust are saved with a reason.
- **Clear revenue definition.** Revenue counts only `Completed` orders. Returned, cancelled and pending orders stay in the clean data but are excluded from revenue (they feed the return and cancellation rates).
- **Report week = latest complete Monday to Sunday week**, so a half-finished week never distorts the comparison.
- **Tested.** The cleaning rules have unit tests (`python -m pytest`).

## Quick start

Requires Python 3.9 or newer.

```bash
git clone https://github.com/debolina696/weekly-sales-report-automation.git
cd weekly-sales-report-automation
pip install -r requirements.txt

# create the inbox folder and copy the sample data into it (still zipped)
mkdir -p data/inbox                                   # Windows: mkdir data\inbox
cp sample_data/sample_raw_data.zip data/inbox/        # Windows: copy sample_data\sample_raw_data.zip data\inbox\

python main.py
```

Open the newest folder in `runs/` and look in `reports/` for the Excel file.

**Using your own data:** put a `.zip` (or a folder) containing `sales_orders.csv`, `products.csv`, `sales_reps.csv` and `weekly_targets.csv` into `data/inbox/` and run `python main.py` again.

**Run the tests:** `python -m pytest`

## Learn how it works

New to this? [`docs/demo_walkthrough.xlsx`](docs/demo_walkthrough.xlsx) walks through a tiny 21-order dataset ([`sample_data/tiny_demo_raw_data.zip`](sample_data/tiny_demo_raw_data.zip)). It shows each problem in the raw data, the rule that fixes it, and Excel formulas that rebuild the pipeline's KPIs so you can check them.

## Project structure

```
weekly-sales-report-automation/
├── main.py                 run the whole pipeline
├── config.py               paths and business rules
├── requirements.txt
├── src/
│   ├── ingest.py           unzip, validate, archive
│   ├── clean.py            cleaning rules + data-quality log
│   ├── kpis.py             KPI calculations
│   ├── charts.py           matplotlib charts
│   └── report.py           Excel report builder
├── tests/                  unit tests for the cleaning rules
├── sample_data/            synthetic raw data (full and tiny demo)
├── sample_run/             example output of one run
├── docs/                   screenshots and the learning walkthrough
├── data/inbox/             drop new raw uploads here (git-ignored)
├── data/archive/           raw uploads, untouched (git-ignored)
└── runs/                   one folder per run (git-ignored)
```

## Tech stack

Python · pandas · NumPy · matplotlib · XlsxWriter · pytest

## Next steps

- Schedule the run weekly (Windows Task Scheduler or cron) and email the report
- Add a sales forecast in the reserved `ml/` folder
- Add a live dashboard (Streamlit or Power BI) on top of the clean data

## About

Built by **Debolina Sorkhel** as a data-analyst portfolio project.
[LinkedIn](https://www.linkedin.com/in/debolina-sorkhel-91647526b/) · [GitHub](https://github.com/debolina696)
