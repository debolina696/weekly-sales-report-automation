"""
Step 5 - Excel report.

Builds one formatted workbook per run:
  Summary | Trend | Regions | Products & Reps | Monthly | Data Quality | Clean Data
Charts are the PNGs from step 4; tables are the KPI tables from step 3.
"""
import numpy as np
import pandas as pd
import xlsxwriter

NAVY, BLUE, GREY = "#1F2937", "#2563EB", "#6B7280"
GOOD_FONT, GOOD_FILL = "#15803D", "#DCFCE7"
BAD_FONT, BAD_FILL = "#B91C1C", "#FEE2E2"

NICE = {
    "week_start": "Week starting", "revenue": "Net revenue", "profit": "Profit", "orders": "Orders",
    "units": "Units", "return_rate_pct": "Return rate", "cancel_rate_pct": "Cancel rate",
    "target": "Target", "attainment_pct": "Target attainment", "margin_pct": "Profit margin",
    "avg_order_value": "Avg order value", "region": "Region", "variance": "Variance vs target",
    "status": "Status", "product_name": "Product", "category": "Category", "sales_rep": "Sales rep",
    "month": "Month", "cost": "Cost of goods", "check": "Check", "rows_affected": "Rows affected",
    "action": "Action taken",
}
MONEY_COLS = {"revenue", "profit", "target", "variance", "cost", "avg_order_value"}
INT_COLS = {"orders", "units", "rows_affected"}


# ---------------------------------------------------------------- helpers
def _clean_value(v):
    if v is None or (not isinstance(v, str) and pd.isna(v)):
        return None
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (np.floating,)):
        return float(v)
    return v


def _to_rows(df, pct_cols=()):
    rows = []
    for rec in df.itertuples(index=False):
        row = []
        for col, v in zip(df.columns, rec):
            v = _clean_value(v)
            if v is not None and col in pct_cols:
                v = v / 100                      # Excel percent format expects a fraction
            row.append(v)
        rows.append(row)
    return rows


class Formats:
    def __init__(self, wb):
        base = {"font_name": "Calibri", "font_size": 10}
        self.wb = wb
        self.title = wb.add_format({**base, "font_size": 20, "bold": True, "font_color": NAVY})
        self.sub = wb.add_format({**base, "font_color": GREY})
        self.h2 = wb.add_format({**base, "font_size": 13, "bold": True, "font_color": NAVY})
        self.text = wb.add_format({**base, "text_wrap": True, "valign": "top"})
        self.money = wb.add_format({**base, "num_format": "$#,##0"})
        self.money2 = wb.add_format({**base, "num_format": "$#,##0.00"})
        self.int = wb.add_format({**base, "num_format": "#,##0"})
        self.pct = wb.add_format({**base, "num_format": "0.0%"})
        self.date = wb.add_format({**base, "num_format": "dd mmm yyyy"})
        self.plain = wb.add_format(base)
        self.good = wb.add_format({"font_color": GOOD_FONT, "bg_color": GOOD_FILL})
        self.bad = wb.add_format({"font_color": BAD_FONT, "bg_color": BAD_FILL})
        self.base = base
        self.header = wb.add_format({**base, "bold": True, "font_color": "white", "bg_color": NAVY,
                                     "align": "center", "valign": "vcenter", "text_wrap": True})

    def for_col(self, name, series=None):
        if name in MONEY_COLS:
            return self.money
        if name.endswith("_pct"):
            return self.pct
        if name in INT_COLS:
            return self.int
        if series is not None and pd.api.types.is_datetime64_any_dtype(series):
            return self.date
        return self.plain


def write_table(wb, ws, f, df, row, col=0, style="Table Style Medium 2", widths=True, nice=NICE):
    """Write df as an Excel table at (row, col). Returns the next free row."""
    df = df.copy()
    pct_cols = {c for c in df.columns if str(c).endswith("_pct")}
    columns = [{"header": nice.get(c, str(c).replace("_", " ").title()),
                "header_format": f.header,
                "format": f.for_col(str(c), df[c])} for c in df.columns]
    n = len(df)
    ws.add_table(row, col, row + max(n, 1), col + len(df.columns) - 1, {
        "data": _to_rows(df, pct_cols), "columns": columns, "style": style,
    })
    if widths:
        for j, c in enumerate(df.columns):
            header = nice.get(c, str(c))
            longest = max([len(str(header))] + [len(str(x)) for x in df[c].head(200)])
            ws.set_column(col + j, col + j, min(max(12, longest + 3), 48))
    return row + n + 2


def conditional_attainment(ws, f, first_row, last_row, col):
    rng = (first_row, col, last_row, col)
    ws.conditional_format(*rng, {"type": "cell", "criteria": ">=", "value": 1, "format": f.good})
    ws.conditional_format(*rng, {"type": "cell", "criteria": "<", "value": 1, "format": f.bad})


def insert_chart(ws, path, cell, scale=0.5):
    ws.insert_image(cell, str(path), {"x_scale": scale, "y_scale": scale, "object_position": 2})


# ---------------------------------------------------------------- insights
def make_insights(k):
    h = k["headline"].set_index("metric")
    reg = k["region_week"]
    rev, att = h.loc["Net revenue"], h.loc["Target attainment %"]
    ret, canc, mar = h.loc["Return rate %"], h.loc["Cancellation rate %"], h.loc["Profit margin %"]
    met = int((reg["status"] == "Met").sum())
    best, worst = reg.iloc[0], reg.iloc[-1]
    prod, rep = k["top_products"].iloc[0], k["top_reps"].iloc[0]
    direction = "up" if rev["change"] >= 0 else "down"
    return [
        f"Net revenue was ${rev['this_week']:,.0f}, {direction} {abs(rev['change']):.1f}% vs last week (${rev['last_week']:,.0f}).",
        f"Overall target attainment was {att['this_week']:.0f}% ({att['change']:+.0f} pp vs last week).",
        f"{met} of {len(reg)} regions met target. Best: {best['region']} ({best['attainment_pct']:.0f}%). "
        f"Lowest: {worst['region']} ({worst['attainment_pct']:.0f}%).",
        f"Profit margin was {mar['this_week']:.1f}% ({mar['change']:+.1f} pp vs last week).",
        f"Return rate {ret['this_week']:.1f}% ({ret['change']:+.1f} pp) and cancellation rate "
        f"{canc['this_week']:.1f}% ({canc['change']:+.1f} pp).",
        f"Top product: {prod['product_name']} (${prod['revenue']:,.0f}). Top rep: {rep['sales_rep']} (${rep['revenue']:,.0f}).",
    ]


# ---------------------------------------------------------------- sheets
LOWER_IS_BETTER = {"Return rate %", "Cancellation rate %"}
MONEY_ROWS = {"Net revenue", "Profit", "Avg order value"}
PCT_ROWS = {"Profit margin %", "Return rate %", "Cancellation rate %", "Target attainment %"}


def sheet_summary(wb, f, k, charts):
    ws = wb.add_worksheet("Summary")
    ws.hide_gridlines(2)
    ws.set_column("A:A", 26); ws.set_column("B:D", 15); ws.set_column("E:E", 3)
    meta = k["meta"]
    ws.write("A1", "Weekly Sales Report", f.title)
    ws.write("A2", f"Week: {meta['report_week_start']:%d %b %Y} to {meta['report_week_end']:%d %b %Y}   |   "
                   f"Data through {meta['data_through']:%d %b %Y}", f.sub)
    ws.write("A3", "Revenue = " + meta["revenue_definition"].replace("net_revenue of orders with status: ", "net revenue of ") + " orders only.", f.sub)

    ws.write("A5", "Key metrics", f.h2)
    head = wb.add_format({**f.base, "bold": True, "font_color": "white", "bg_color": NAVY, "align": "right"})
    head_l = wb.add_format({**f.base, "bold": True, "font_color": "white", "bg_color": NAVY})
    for c, (txt, fmt) in enumerate([("Metric", head_l), ("This week", head), ("Last week", head), ("Change", head)]):
        ws.write(5, c, txt, fmt)
    r = 6
    for rec in k["headline"].itertuples(index=False):
        m = rec.metric
        val_fmt = f.money if m in MONEY_ROWS else (f.pct if m in PCT_ROWS else f.int)
        scale = 100 if m in PCT_ROWS else 1
        change = rec.change
        good = None if pd.isna(change) else ((change < 0) if m in LOWER_IS_BETTER else (change >= 0))
        color = GREY if good is None else (GOOD_FONT if good else BAD_FONT)
        num = '+0.0%;-0.0%' if rec.change_unit == "%" else '+0.0" pp";-0.0" pp"'
        chg_fmt = wb.add_format({**f.base, "font_color": color, "bold": True, "align": "right", "num_format": num})
        ws.write(r, 0, m, f.plain)
        ws.write(r, 1, rec.this_week / scale, val_fmt)
        ws.write(r, 2, rec.last_week / scale, val_fmt)
        if pd.isna(change):
            ws.write_blank(r, 3, None, chg_fmt)
        else:
            ws.write(r, 3, change / 100 if rec.change_unit == "%" else change, chg_fmt)
        r += 1

    r += 1
    ws.write(r, 0, "Key insights", f.h2); r += 1
    for line in make_insights(k):
        ws.merge_range(r, 0, r, 3, "•  " + line, f.text)
        ws.set_row(r, 30)
        r += 1
    insert_chart(ws, charts["01_weekly_revenue_vs_target.png"], "F2", 0.5)
    insert_chart(ws, charts["02_region_vs_target.png"], "F23", 0.5)
    ws.set_landscape(); ws.set_paper(9); ws.fit_to_pages(1, 1)
    return ws


def sheet_trend(wb, f, k, charts):
    ws = wb.add_worksheet("Trend")
    ws.write("A1", "Weekly trend (last 26 weeks)", f.h2)
    w = k["weekly"].loc[:k["meta"]["report_week_start"]].tail(26).reset_index()
    cols = ["week_start", "revenue", "target", "attainment_pct", "profit", "margin_pct",
            "orders", "units", "avg_order_value", "return_rate_pct", "cancel_rate_pct"]
    end = write_table(wb, ws, f, w[cols], 2)
    conditional_attainment(ws, f, 3, 2 + len(w), 3)
    ws.freeze_panes(3, 1)
    insert_chart(ws, charts["01_weekly_revenue_vs_target.png"], "M3", 0.55)
    return ws


def sheet_regions(wb, f, k, charts):
    ws = wb.add_worksheet("Regions")
    meta = k["meta"]
    ws.write("A1", f"Regions vs target: week of {meta['report_week_start']:%d %b %Y}", f.h2)
    reg = k["region_week"][["region", "target", "revenue", "variance", "attainment_pct", "status",
                            "profit", "margin_pct", "orders"]]
    end = write_table(wb, ws, f, reg, 2)
    conditional_attainment(ws, f, 3, 2 + len(reg), 4)
    ws.conditional_format(3, 5, 2 + len(reg), 5, {"type": "text", "criteria": "containing", "value": "Met", "format": f.good})
    ws.conditional_format(3, 5, 2 + len(reg), 5, {"type": "text", "criteria": "containing", "value": "Missed", "format": f.bad})
    insert_chart(ws, charts["02_region_vs_target.png"], f"A{end + 2}", 0.55)
    insert_chart(ws, charts["05_attainment_heatmap.png"], f"A{end + 24}", 0.55)
    return ws


def sheet_products(wb, f, k, charts):
    ws = wb.add_worksheet("Products & Reps")
    ws.write("A1", "Top 5 products (report week)", f.h2)
    end = write_table(wb, ws, f, k["top_products"], 2)
    ws.write(end, 0, "Top 5 sales reps (report week)", f.h2)
    end = write_table(wb, ws, f, k["top_reps"], end + 1, widths=False)
    insert_chart(ws, charts["03_top_products.png"], f"A{end + 2}", 0.55)
    return ws


def sheet_monthly(wb, f, k, charts):
    ws = wb.add_worksheet("Monthly")
    ws.write("A1", "Monthly summary", f.h2)
    m = k["monthly"][["month", "revenue", "cost", "profit", "margin_pct", "orders"]]
    write_table(wb, ws, f, m, 2)
    insert_chart(ws, charts["04_monthly_revenue_profit.png"], "I3", 0.55)
    return ws


def sheet_quality(wb, f, log, rejected_rows, raw_rows):
    ws = wb.add_worksheet("Data Quality")
    ws.write("A1", "Data quality log: what was fixed before analysis", f.h2)
    ws.write("A2", f"Rows rejected (see logs/rejected_rows.csv): {rejected_rows:,}", f.sub)
    write_table(wb, ws, f, log, 3, widths=False)
    ws.set_column("A:A", 50); ws.set_column("B:B", 15); ws.set_column("C:C", 60)
    return ws


def sheet_data(wb, f, orders):
    ws = wb.add_worksheet("Clean Data")
    df = orders.copy()
    nice = {c: c.replace("_", " ").title() for c in df.columns}
    nice["discount_pct"] = "Discount %"
    df2 = df.copy()
    for c in ["order_date", "week_start", "ship_date"]:
        df2[c] = pd.to_datetime(df2[c])
    columns = []
    for c in df2.columns:
        fmt = f.date if "date" in c or c == "week_start" else (
            f.money2 if c in {"unit_price", "gross_sales", "net_revenue", "unit_cost", "total_cost", "profit"} else f.plain)
        columns.append({"header": nice[c], "header_format": f.header, "format": fmt})
    ws.add_table(0, 0, len(df2), len(df2.columns) - 1,
                 {"data": _to_rows(df2), "columns": columns, "style": "Table Style Light 9"})
    ws.freeze_panes(1, 1)
    ws.set_column(0, len(df2.columns) - 1, 14)
    return ws


# ---------------------------------------------------------------- main entry
def build_report(k, orders, log, rejected_rows, chart_files, out_path):
    charts = {p.name: p for p in chart_files}
    wb = xlsxwriter.Workbook(str(out_path), {"nan_inf_to_errors": True})
    wb.set_properties({"title": "Weekly Sales Report", "subject": "Automated weekly sales report",
                       "comments": "Generated by weekly-sales-report-automation"})
    f = Formats(wb)
    sheet_summary(wb, f, k, charts)
    sheet_trend(wb, f, k, charts)
    sheet_regions(wb, f, k, charts)
    sheet_products(wb, f, k, charts)
    sheet_monthly(wb, f, k, charts)
    sheet_quality(wb, f, log, rejected_rows, None)
    sheet_data(wb, f, orders)
    for ws in wb.worksheets():            # print layout: A4 landscape, one page wide
        ws.set_landscape(); ws.set_paper(9)
        if ws.get_name() != "Summary":
            ws.fit_to_pages(1, 0)
    wb.close()
    return out_path
