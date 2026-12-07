"""
Step 2 - Clean.

Turns the messy raw orders into an analysis-ready table and records every
fix in a data-quality log. Raw data is never modified: cleaning works on a copy.
"""
import numpy as np
import pandas as pd

import config

# (strptime format, regex that identifies it) - the separator tells d/m from m-d
DATE_FORMATS = [
    ("%Y-%m-%d",  r"^\d{4}-\d{2}-\d{2}$"),
    ("%d/%m/%Y",  r"^\d{1,2}/\d{1,2}/\d{4}$"),
    ("%m-%d-%Y",  r"^\d{1,2}-\d{1,2}-\d{4}$"),
    ("%b %d, %Y", r"^[A-Za-z]{3} \d{1,2}, \d{4}$"),
]


class QualityLog:
    """Collects one row per check: what was found and what we did about it."""

    def __init__(self):
        self.rows = []

    def add(self, check, rows_affected, action):
        self.rows.append({"check": check, "rows_affected": int(rows_affected), "action": action})

    def to_frame(self):
        return pd.DataFrame(self.rows, columns=["check", "rows_affected", "action"])


def _read(path) -> pd.DataFrame:
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    df.columns = [c.strip().lower() for c in df.columns]
    for col in df.columns:
        df[col] = df[col].str.strip()
    return df.replace({"": np.nan})


def parse_dates(series: pd.Series) -> pd.Series:
    """Parse a column that mixes several date formats."""
    text = series.fillna("")
    out = pd.Series(pd.NaT, index=series.index, dtype="datetime64[ns]")
    for fmt, pattern in DATE_FORMATS:
        mask = text.str.match(pattern)
        if mask.any():
            out.loc[mask] = pd.to_datetime(text[mask], format=fmt, errors="coerce")
    return out


def clean_orders(files: dict):
    """
    files: {required file name: path}
    Returns (clean_orders, products, targets, quality_log, rejected_rows)
    """
    log = QualityLog()
    rejected = []

    products = _read(files[config.PRODUCTS_FILE])
    for col in ["unit_cost", "list_price"]:
        products[col] = pd.to_numeric(products[col], errors="coerce")
    reps = _read(files[config.REPS_FILE])
    reps["region"] = reps["region"].str.title()
    rep_to_region = dict(zip(reps["sales_rep"], reps["region"]))
    valid_regions = set(reps["region"])

    targets = _read(files[config.TARGETS_FILE])
    targets["week_start"] = parse_dates(targets["week_start"])
    targets["region"] = targets["region"].str.title()
    targets["sales_target"] = pd.to_numeric(targets["sales_target"], errors="coerce")
    bad_targets = targets[targets.isna().any(axis=1)]
    if len(bad_targets):
        log.add("Weekly targets: missing/invalid values", len(bad_targets), "Rows dropped")
        targets = targets.drop(bad_targets.index)

    df = _read(files[config.ORDERS_FILE])
    log.add("Raw orders loaded", len(df), "Starting row count")

    def reject(mask, reason):
        if mask.any():
            bad = df.loc[mask].copy()
            bad["reject_reason"] = reason
            rejected.append(bad)
            log.add(f"Rejected: {reason}", mask.sum(), "Moved to rejected_rows.csv")
            return df.loc[~mask]
        return df

    # 1. Exact duplicate rows ------------------------------------------------
    n = df.duplicated().sum()
    log.add("Exact duplicate rows", n, "Removed (kept first)")
    df = df.drop_duplicates()
    n = df["order_id"].duplicated().sum()
    log.add("Repeated order_id with different values", n, "Removed (kept first)")
    df = df.drop_duplicates(subset="order_id").copy()

    # 2. Dates ---------------------------------------------------------------
    n_nonstandard = (~df["order_date"].fillna("").str.match(DATE_FORMATS[0][1])).sum()
    df["order_date"] = parse_dates(df["order_date"])
    log.add("Order dates in non-ISO format", n_nonstandard, "Converted to YYYY-MM-DD")
    df["ship_date"] = parse_dates(df["ship_date"])
    log.add("Missing ship_date", df["ship_date"].isna().sum(), "Left blank (not shipped / unknown)")
    df = reject(df["order_date"].isna(), "order_date missing or unparseable")
    df = reject(df["order_date"] > pd.Timestamp.today().normalize(), "order_date is in the future")

    # 3. Region --------------------------------------------------------------
    cleaned_region = df["region"].str.strip().str.title()
    n = (df["region"].notna() & (df["region"] != cleaned_region)).sum()
    log.add("Region text inconsistent (case / spaces)", n, "Standardised to Title Case")
    df["region"] = cleaned_region
    needs_fix = df["region"].isna() | ~df["region"].isin(valid_regions)
    df.loc[needs_fix, "region"] = df.loc[needs_fix, "sales_rep"].map(rep_to_region)
    log.add("Region missing / invalid", needs_fix.sum(), "Filled from sales_rep lookup")
    df = reject(df["region"].isna(), "region cannot be determined")

    # 4. Order status --------------------------------------------------------
    status_map = {"completed": "Completed", "complete": "Completed",
                  "returned": "Returned", "cancelled": "Cancelled",
                  "canceled": "Cancelled", "pending": "Pending"}
    new_status = df["order_status"].str.lower().map(status_map)
    n = (new_status.notna() & (new_status != df["order_status"])).sum()
    log.add("Order status spelled inconsistently", n, "Standardised (e.g. 'COMPLETE' -> 'Completed')")
    df["order_status"] = new_status
    df = reject(df["order_status"].isna(), "unknown order_status")

    # 5. Numbers -------------------------------------------------------------
    for col in ["quantity", "unit_price", "discount_pct"]:
        df[col] = pd.to_numeric(df[col], errors="coerce")

    frac = (df["discount_pct"] > 0) & (df["discount_pct"] <= 1)
    log.add("Discount stored as fraction (0.10 instead of 10)", frac.sum(), "Multiplied by 100")
    df.loc[frac, "discount_pct"] = df.loc[frac, "discount_pct"] * 100
    df["discount_pct"] = df["discount_pct"].fillna(0)
    df = reject((df["discount_pct"] < 0) | (df["discount_pct"] > 100), "discount outside 0-100")

    neg = df["quantity"] < 0
    log.add("Negative quantity", neg.sum(), "Converted to positive (assumed sign error)")
    df.loc[neg, "quantity"] = df.loc[neg, "quantity"].abs()
    df = reject(df["quantity"].isna() | (df["quantity"] == 0), "quantity missing or zero")
    df = reject(df["quantity"] > config.MAX_QUANTITY, f"quantity outlier (> {config.MAX_QUANTITY})")

    # 6. Products & prices -----------------------------------------------------
    df = reject(~df["product_id"].isin(products["product_id"]), "unknown product_id")
    list_price = df["product_id"].map(products.set_index("product_id")["list_price"])
    miss = df["unit_price"].isna()
    log.add("Missing unit_price", miss.sum(), "Filled with product list_price")
    df.loc[miss, "unit_price"] = list_price[miss]

    # 7. Customer ------------------------------------------------------------
    miss = df["customer_id"].isna()
    log.add("Missing customer_id", miss.sum(), f"Set to '{config.UNKNOWN_CUSTOMER}'")
    df.loc[miss, "customer_id"] = config.UNKNOWN_CUSTOMER

    # 8. Logic check ---------------------------------------------------------
    n = (df["ship_date"] < df["order_date"]).sum()
    log.add("ship_date earlier than order_date", n, "Flagged only (kept)")

    # 9. Enrich: product info + money columns -----------------------------------
    df = df.merge(products[["product_id", "product_name", "category", "unit_cost"]],
                  on="product_id", how="left")
    df["quantity"] = df["quantity"].astype(int)
    df["gross_sales"] = df["quantity"] * df["unit_price"]
    df["net_revenue"] = df["gross_sales"] * (1 - df["discount_pct"] / 100)
    df["total_cost"] = df["quantity"] * df["unit_cost"]
    df["profit"] = df["net_revenue"] - df["total_cost"]
    df["week_start"] = (df["order_date"] - pd.to_timedelta(df["order_date"].dt.dayofweek, unit="D")).dt.normalize()
    df["month"] = df["order_date"].dt.to_period("M").astype(str)
    money = ["unit_price", "gross_sales", "net_revenue", "unit_cost", "total_cost", "profit"]
    df[money] = df[money].round(2)

    columns = ["order_id", "order_date", "week_start", "month", "customer_id", "region",
               "sales_rep", "product_id", "product_name", "category", "quantity",
               "unit_price", "discount_pct", "gross_sales", "net_revenue", "unit_cost",
               "total_cost", "profit", "payment_method", "order_status", "ship_date"]
    df = df[columns].sort_values(["order_date", "order_id"]).reset_index(drop=True)

    log.add("Clean orders produced", len(df), "Final row count")
    rejected_df = pd.concat(rejected, ignore_index=True) if rejected else pd.DataFrame()
    return df, products, targets, log.to_frame(), rejected_df
