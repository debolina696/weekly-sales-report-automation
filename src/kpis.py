"""
Step 3 - KPIs.

Turns the clean orders into the tables the report and charts use.
Business rule: REVENUE = net_revenue of orders with status in REVENUE_STATUSES
(Completed only). Returned, Cancelled and Pending orders are NOT counted as
revenue, but they are used for the return and cancellation rates.
"""
import numpy as np
import pandas as pd

REVENUE_STATUSES = ["Completed"]
TREND_WEEKS = 26        # weeks shown in the trend chart / table
HEATMAP_WEEKS = 12      # weeks shown in the region attainment heatmap
TOP_N = 5


def _pct_change(current, previous):
    if previous is None or pd.isna(previous) or previous == 0:
        return np.nan
    return (current - previous) / abs(previous) * 100


def pick_report_week(orders: pd.DataFrame) -> pd.Timestamp:
    """Latest COMPLETE Monday-Sunday week (a week still in progress is skipped)."""
    last_day = orders["order_date"].max()
    today = pd.Timestamp.today().normalize()
    for week in sorted(orders["week_start"].unique(), reverse=True):
        week = pd.Timestamp(week)
        week_end = week + pd.Timedelta(days=6)
        if week_end <= last_day or week_end < today:
            return week
    return pd.Timestamp(orders["week_start"].max())


def weekly_table(orders: pd.DataFrame, targets: pd.DataFrame) -> pd.DataFrame:
    valid = orders[orders["order_status"].isin(REVENUE_STATUSES)]
    weekly = valid.groupby("week_start").agg(
        revenue=("net_revenue", "sum"),
        profit=("profit", "sum"),
        orders=("order_id", "nunique"),
        units=("quantity", "sum"),
    )
    weekly = weekly.reindex(sorted(orders["week_start"].unique()), fill_value=0)

    status = orders.pivot_table(index="week_start", columns="order_status",
                                values="order_id", aggfunc="count", fill_value=0)
    for s in ["Completed", "Returned", "Cancelled", "Pending"]:
        if s not in status.columns:
            status[s] = 0
    sold_or_returned = (status["Completed"] + status["Returned"]).replace(0, np.nan)
    weekly["return_rate_pct"] = status["Returned"] / sold_or_returned * 100
    weekly["cancel_rate_pct"] = status["Cancelled"] / status.sum(axis=1).replace(0, np.nan) * 100

    weekly["target"] = targets.groupby("week_start")["sales_target"].sum()
    weekly["attainment_pct"] = weekly["revenue"] / weekly["target"] * 100
    weekly["margin_pct"] = weekly["profit"] / weekly["revenue"].replace(0, np.nan) * 100
    weekly["avg_order_value"] = weekly["revenue"] / weekly["orders"].replace(0, np.nan)
    return weekly.round(2)


def headline_table(weekly: pd.DataFrame, report_week: pd.Timestamp) -> pd.DataFrame:
    """This week vs last week for the main KPIs."""
    prev_week = report_week - pd.Timedelta(days=7)
    cur, prev = weekly.loc[report_week], weekly.loc[prev_week]
    spec = [  # label, column, change type
        ("Net revenue", "revenue", "pct"),
        ("Profit", "profit", "pct"),
        ("Profit margin %", "margin_pct", "pp"),
        ("Orders", "orders", "pct"),
        ("Units sold", "units", "pct"),
        ("Avg order value", "avg_order_value", "pct"),
        ("Return rate %", "return_rate_pct", "pp"),
        ("Cancellation rate %", "cancel_rate_pct", "pp"),
        ("Target attainment %", "attainment_pct", "pp"),
    ]
    rows = []
    for label, col, kind in spec:
        c, p = cur[col], prev[col]
        change = _pct_change(c, p) if kind == "pct" else (c - p)
        rows.append({"metric": label, "this_week": c, "last_week": p,
                     "change": change, "change_unit": "%" if kind == "pct" else "pp"})
    return pd.DataFrame(rows).round(2)


def region_week_table(orders, targets, report_week) -> pd.DataFrame:
    valid = orders[orders["order_status"].isin(REVENUE_STATUSES)
                   & (orders["week_start"] == report_week)]
    actual = valid.groupby("region").agg(revenue=("net_revenue", "sum"),
                                         profit=("profit", "sum"),
                                         orders=("order_id", "nunique"))
    target = targets[targets["week_start"] == report_week].set_index("region")["sales_target"]
    out = pd.DataFrame({"target": target}).join(actual).fillna(0)
    out["variance"] = out["revenue"] - out["target"]
    out["attainment_pct"] = out["revenue"] / out["target"].replace(0, np.nan) * 100
    out["status"] = np.where(out["attainment_pct"] >= 100, "Met", "Missed")
    out["margin_pct"] = out["profit"] / out["revenue"].replace(0, np.nan) * 100
    return out.sort_values("attainment_pct", ascending=False).round(2).reset_index()


def region_trend_table(orders, targets, report_week) -> pd.DataFrame:
    """Region x week attainment % for the last HEATMAP_WEEKS weeks."""
    first = report_week - pd.Timedelta(weeks=HEATMAP_WEEKS - 1)
    valid = orders[orders["order_status"].isin(REVENUE_STATUSES)
                   & orders["week_start"].between(first, report_week)]
    actual = valid.groupby(["week_start", "region"])["net_revenue"].sum()
    tgt = targets[targets["week_start"].between(first, report_week)].set_index(["week_start", "region"])["sales_target"]
    att = (actual.reindex(tgt.index, fill_value=0) / tgt * 100).round(1)
    return att.unstack("week_start").sort_index()


def top_table(orders, report_week, by, extra=None) -> pd.DataFrame:
    valid = orders[orders["order_status"].isin(REVENUE_STATUSES)
                   & (orders["week_start"] == report_week)]
    keys = [by] + ([extra] if extra else [])
    out = valid.groupby(keys).agg(revenue=("net_revenue", "sum"),
                                  profit=("profit", "sum"),
                                  units=("quantity", "sum"),
                                  orders=("order_id", "nunique"))
    out["margin_pct"] = out["profit"] / out["revenue"].replace(0, np.nan) * 100
    return out.sort_values("revenue", ascending=False).head(TOP_N).round(2).reset_index()


def monthly_table(orders) -> pd.DataFrame:
    valid = orders[orders["order_status"].isin(REVENUE_STATUSES)]
    m = valid.groupby("month").agg(revenue=("net_revenue", "sum"),
                                   profit=("profit", "sum"),
                                   orders=("order_id", "nunique"))
    m["cost"] = m["revenue"] - m["profit"]
    m["margin_pct"] = m["profit"] / m["revenue"] * 100
    return m.round(2).reset_index()


def calculate_kpis(orders: pd.DataFrame, targets: pd.DataFrame) -> dict:
    report_week = pick_report_week(orders)
    weekly = weekly_table(orders, targets)
    meta = {
        "report_week_start": report_week,
        "report_week_end": report_week + pd.Timedelta(days=6),
        "data_through": orders["order_date"].max(),
        "revenue_definition": "net_revenue of orders with status: " + ", ".join(REVENUE_STATUSES),
    }
    return {
        "meta": meta,
        "headline": headline_table(weekly, report_week),
        "weekly": weekly,
        "region_week": region_week_table(orders, targets, report_week),
        "region_trend": region_trend_table(orders, targets, report_week),
        "top_products": top_table(orders, report_week, "product_name", "category"),
        "top_reps": top_table(orders, report_week, "sales_rep", "region"),
        "monthly": monthly_table(orders),
    }
