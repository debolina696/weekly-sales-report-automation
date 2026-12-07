"""Unit tests for the cleaning rules. Run with:  python -m pytest"""
import csv

import pandas as pd
import pytest

import config
from src import clean


def _write(path, header, rows):
    with open(path, "w", newline="") as f:      # csv module quotes values that contain commas
        writer = csv.writer(f)
        writer.writerow(header)
        writer.writerows(rows)


@pytest.fixture
def files(tmp_path):
    """A tiny upload: every order below has exactly one known problem."""
    _write(tmp_path / "products.csv", ["product_id", "product_name", "category", "unit_cost", "list_price"],
           [["P1", "Mouse", "Electronics", "10", "20"], ["P2", "Chair", "Furniture", "50", "100"]])
    _write(tmp_path / "sales_reps.csv", ["sales_rep", "region"], [["Ann", "North"], ["Bob", "South"]])
    _write(tmp_path / "weekly_targets.csv", ["week_start", "region", "sales_target"],
           [["2025-01-06", "North", "1000"], ["2025-01-06", "South", "1000"]])
    header = ["order_id", "order_date", "customer_id", "region", "sales_rep", "product_id", "quantity",
              "unit_price", "discount_pct", "payment_method", "order_status", "ship_date"]
    rows = [
        ["O1", "2025-01-07", "C1", "North", "Ann", "P1", "2", "20", "0", "Cash", "Completed", "2025-01-08"],
        ["O1", "2025-01-07", "C1", "North", "Ann", "P1", "2", "20", "0", "Cash", "Completed", "2025-01-08"],   # duplicate
        ["O2", "08/01/2025", "C2", "", "Bob", "P2", "1", "100", "0", "Cash", "Completed", ""],                 # d/m date, no region
        ["O3", "Jan 09, 2025", "C3", " NORTH ", "Ann", "P1", "1", "20", "0.1", "Cash", "COMPLETE", ""],        # text date, caps, fraction discount
        ["O4", "01-10-2025", "C4", "South", "Bob", "P1", "-3", "20", "0", "Cash", "Completed", ""],            # m-d-Y date, negative qty
        ["O5", "2025-01-11", "C5", "South", "Bob", "P1", "999", "20", "0", "Cash", "Completed", ""],           # outlier qty
        ["O6", "2025-01-12", "", "North", "Ann", "P2", "1", "", "0", "Cash", "Completed", ""],                 # no price, no customer
    ]
    _write(tmp_path / "sales_orders.csv", header, rows)
    return {name: tmp_path / name for name in config.REQUIRED_FILES}


def run(files):
    orders, products, targets, log, rejected = clean.clean_orders(files)
    return orders.set_index("order_id"), log, rejected


def test_parse_dates_handles_all_four_formats():
    s = pd.Series(["2025-01-07", "08/01/2025", "01-10-2025", "Jan 09, 2025", "garbage", None])
    out = clean.parse_dates(s)
    assert list(out[:4]) == [pd.Timestamp("2025-01-07"), pd.Timestamp("2025-01-08"),
                             pd.Timestamp("2025-01-10"), pd.Timestamp("2025-01-09")]
    assert out[4:].isna().all()


def test_duplicate_orders_are_removed(files):
    orders, log, _ = run(files)
    assert orders.index.is_unique
    assert log.set_index("check").loc["Exact duplicate rows", "rows_affected"] == 1


def test_region_status_and_discount_are_standardised(files):
    orders, _, _ = run(files)
    assert orders.loc["O2", "region"] == "South"          # filled from sales rep
    assert orders.loc["O3", "region"] == "North"          # ' NORTH ' -> 'North'
    assert orders.loc["O3", "order_status"] == "Completed"  # 'COMPLETE' -> 'Completed'
    assert orders.loc["O3", "discount_pct"] == pytest.approx(10.0)  # 0.1 -> 10


def test_negative_quantity_fixed_and_outlier_rejected(files):
    orders, _, rejected = run(files)
    assert orders.loc["O4", "quantity"] == 3
    assert "O5" not in orders.index
    assert "O5" in set(rejected["order_id"])


def test_missing_price_and_customer_are_filled(files):
    orders, _, _ = run(files)
    assert orders.loc["O6", "unit_price"] == 100          # product list price
    assert orders.loc["O6", "customer_id"] == config.UNKNOWN_CUSTOMER


def test_money_columns_are_consistent(files):
    orders, _, _ = run(files)
    row = orders.loc["O3"]                                 # 1 x 20, 10% off, cost 10
    assert row["net_revenue"] == pytest.approx(18.0)
    assert row["profit"] == pytest.approx(8.0)
