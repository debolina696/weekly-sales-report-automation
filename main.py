"""
Run the whole pipeline:   python main.py

  inbox -> archive (raw, untouched) -> clean -> runs/<date>_weekly_sales/...
"""
import json
import shutil
from datetime import datetime

import config
from src import charts, clean, ingest, kpis, report


def make_run_dir():
    """Create runs/YYYY-MM-DD_weekly_sales (adds _2, _3 ... if it already exists)."""
    base = f"{datetime.now():%Y-%m-%d}_{config.RUN_NAME_SUFFIX}"
    run_dir, n = config.RUNS_DIR / base, 1
    while run_dir.exists():
        n += 1
        run_dir = config.RUNS_DIR / f"{base}_{n}"
    for sub in config.RUN_SUBFOLDERS:
        (run_dir / sub).mkdir(parents=True)
    return run_dir


def main():
    print("Step 1/5  Ingest")
    result = ingest.ingest()
    run_dir = None
    try:
        print("Step 2/5  Clean")
        orders, products, targets, log, rejected = clean.clean_orders(result.files)

        run_dir = make_run_dir()
        out = run_dir / "clean_data"
        orders.to_csv(out / "sales_clean.csv", index=False)
        products.to_csv(out / "products_clean.csv", index=False)
        targets.to_csv(out / "weekly_targets_clean.csv", index=False)
        log.to_csv(run_dir / "logs" / "data_quality_log.csv", index=False)
        if len(rejected):
            rejected.to_csv(run_dir / "logs" / "rejected_rows.csv", index=False)

        print("Step 3/5  KPIs")
        k = kpis.calculate_kpis(orders, targets)
        tables = run_dir / "reports" / "kpi_tables"
        tables.mkdir(parents=True, exist_ok=True)
        for name in ["headline", "weekly", "region_week", "region_trend",
                     "top_products", "top_reps", "monthly"]:
            k[name].to_csv(tables / f"{name}.csv", index=name in ("weekly", "region_trend"))

        print("Step 4/5  Charts")
        chart_files = charts.make_all(k, run_dir / "charts")

        print("Step 5/5  Excel report")
        report_file = run_dir / "reports" / f"{datetime.now():%Y-%m-%d}_weekly_sales_report.xlsx"
        report.build_report(k, orders, log, len(rejected), chart_files, report_file)

        summary = {
            "report_file": report_file.name,
            "report_week": f"{k['meta']['report_week_start']:%Y-%m-%d} to {k['meta']['report_week_end']:%Y-%m-%d}",
            "charts": [p.name for p in chart_files],
            "run_created": datetime.now().isoformat(timespec="seconds"),
            "raw_archive": result.archive_path.name,
            "clean_rows": len(orders),
            "rejected_rows": len(rejected),
            "date_range": [str(orders["order_date"].min().date()),
                           str(orders["order_date"].max().date())],
        }
        (run_dir / "run_summary.json").write_text(json.dumps(summary, indent=2))

        ingest.clear_inbox(result)   # only after everything succeeded
    except Exception:
        result.archive_path.unlink(missing_ok=True)   # raw upload is still in inbox
        if run_dir is not None:
            shutil.rmtree(run_dir, ignore_errors=True)
        raise
    finally:
        shutil.rmtree(result.staging_dir, ignore_errors=True)

    print(f"\nDone. Results in: {run_dir}")
    print(log.to_string(index=False))


if __name__ == "__main__":
    main()
