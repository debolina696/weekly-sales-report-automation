"""
Step 4 - Charts.

Draws the report charts as PNG files. Uses matplotlib's Figure class directly
(no pyplot), so it works the same in Jupyter, a terminal, or a scheduled job.
"""
import numpy as np
import pandas as pd
from matplotlib.figure import Figure
from matplotlib.dates import DateFormatter
from matplotlib.ticker import FuncFormatter

BLUE, GREY, LIGHT = "#2563EB", "#6B7280", "#CBD5E1"
GREEN, RED, TEXT = "#15803D", "#B91C1C", "#111827"
DPI = 150


def _num(x):
    """12.0 -> '12', 5.83 -> '5.8' (no trailing .0)"""
    return f"{x:.1f}".rstrip("0").rstrip(".")


def _money(x, _pos=None):
    # "\\$" because matplotlib reads a bare "$" as the start of a math formula
    sign = "-" if x < 0 else ""
    x = abs(x)
    if x >= 1_000_000:
        return f"{sign}\\${_num(x / 1_000_000)}M"
    if x >= 1_000:
        return f"{sign}\\${_num(x / 1_000)}K"
    return f"{sign}\\${x:.0f}"


def _style(ax, grid_axis="y"):
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(LIGHT)
    ax.tick_params(colors=GREY, labelsize=9)
    ax.grid(axis=grid_axis, color="#E5E7EB", linewidth=0.8)
    ax.set_axisbelow(True)


def _title(fig, title, subtitle):
    fig.text(0.06, 0.95, title, fontsize=14, fontweight="bold", color=TEXT, ha="left", va="top")
    fig.text(0.06, 0.895, subtitle, fontsize=10, color=GREY, ha="left", va="top")


def _save(fig, path):
    fig.savefig(path, dpi=DPI, facecolor="white")
    return path


def weekly_trend(kpis, out_dir):
    meta, weekly = kpis["meta"], kpis["weekly"]
    w = weekly.loc[:meta["report_week_start"]].tail(26)
    fig = Figure(figsize=(10, 5.2)); ax = fig.add_axes([0.08, 0.14, 0.89, 0.66])
    ax.plot(w.index, w["target"], color=GREY, linestyle="--", linewidth=1.6, label="Target")
    ax.plot(w.index, w["revenue"], color=BLUE, linewidth=2.4, label="Net revenue")
    ax.scatter([w.index[-1]], [w["revenue"].iloc[-1]], color=BLUE, s=45, zorder=3)
    ax.yaxis.set_major_formatter(FuncFormatter(_money)); ax.set_ylim(bottom=0)
    ax.xaxis.set_major_formatter(DateFormatter("%d %b %y"))
    ax.legend(frameon=False, loc="lower left", ncol=2, fontsize=9)
    _style(ax)
    last = w.iloc[-1]
    _title(fig, "Weekly net revenue vs target",
           f"Last {len(w)} weeks. Latest week: {_money(last['revenue'])} "
           f"= {last['attainment_pct']:.0f}% of the {_money(last['target'])} target")
    return _save(fig, out_dir / "01_weekly_revenue_vs_target.png")


def region_vs_target(kpis, out_dir):
    r = kpis["region_week"]
    fig = Figure(figsize=(10, 5.2)); ax = fig.add_axes([0.08, 0.12, 0.89, 0.68])
    x, width = np.arange(len(r)), 0.38
    ax.bar(x - width / 2, r["target"], width, color=LIGHT, label="Target")
    ax.bar(x + width / 2, r["revenue"], width, color=BLUE, label="Net revenue")
    for xi, row in zip(x, r.itertuples()):
        color = GREEN if row.attainment_pct >= 100 else RED
        ax.text(xi + width / 2, row.revenue, f"{row.attainment_pct:.0f}%", ha="center",
                va="bottom", fontsize=10, fontweight="bold", color=color)
    ax.set_xticks(x); ax.set_xticklabels(r["region"], fontsize=10, color=TEXT)
    ax.yaxis.set_major_formatter(FuncFormatter(_money))
    ax.legend(frameon=False, loc="upper right", ncol=2, fontsize=9)
    _style(ax)
    met = int((r["attainment_pct"] >= 100).sum())
    wk = kpis["meta"]["report_week_start"]
    _title(fig, "Regions vs weekly target",
           f"Week of {wk:%d %b %Y}: {met} of {len(r)} regions met target (label = % of target)")
    return _save(fig, out_dir / "02_region_vs_target.png")


def top_products(kpis, out_dir):
    t = kpis["top_products"].iloc[::-1]
    fig = Figure(figsize=(10, 4.8)); ax = fig.add_axes([0.22, 0.12, 0.72, 0.68])
    bars = ax.barh(t["product_name"], t["revenue"], color=BLUE, height=0.6)
    for bar, row in zip(bars, t.itertuples()):
        ax.text(bar.get_width(), bar.get_y() + bar.get_height() / 2,
                f"  {_money(row.revenue)}  ({row.margin_pct:.0f}% margin)",
                va="center", fontsize=9, color=TEXT)
    ax.xaxis.set_major_formatter(FuncFormatter(_money))
    ax.set_xlim(0, t["revenue"].max() * 1.3)
    _style(ax, grid_axis="x"); ax.tick_params(axis="y", labelsize=10, colors=TEXT)
    wk = kpis["meta"]["report_week_start"]
    _title(fig, "Top 5 products by net revenue", f"Week of {wk:%d %b %Y}")
    return _save(fig, out_dir / "03_top_products.png")


def monthly_revenue(kpis, out_dir):
    m = kpis["monthly"]
    labels = [pd.Period(p).strftime("%b %y") for p in m["month"]]
    fig = Figure(figsize=(10, 5.2)); ax = fig.add_axes([0.08, 0.17, 0.89, 0.63])
    x = np.arange(len(m))
    ax.bar(x, m["profit"], color=BLUE, label="Profit")
    ax.bar(x, m["cost"], bottom=m["profit"], color=LIGHT, label="Cost of goods")
    ax.set_xticks(x); ax.set_xticklabels(labels, rotation=45, ha="right")
    ax.yaxis.set_major_formatter(FuncFormatter(_money))
    ax.legend(frameon=False, loc="upper left", ncol=2, fontsize=9)
    _style(ax)
    _title(fig, "Monthly net revenue: profit and cost",
           f"Bar height = net revenue. Overall margin {m['profit'].sum() / m['revenue'].sum() * 100:.0f}%")
    return _save(fig, out_dir / "04_monthly_revenue_profit.png")


def attainment_heatmap(kpis, out_dir):
    h = kpis["region_trend"]
    fig = Figure(figsize=(10, 4.6)); ax = fig.add_axes([0.10, 0.14, 0.76, 0.66])
    img = ax.imshow(h.values, cmap="RdYlGn", vmin=50, vmax=150, aspect="auto")
    ax.set_xticks(range(h.shape[1])); ax.set_xticklabels([f"{c:%d %b}" for c in h.columns], rotation=45, ha="right", fontsize=9)
    ax.set_yticks(range(h.shape[0])); ax.set_yticklabels(h.index, fontsize=10)
    for i in range(h.shape[0]):
        for j in range(h.shape[1]):
            v = h.values[i, j]
            if not np.isnan(v):
                dark_cell = v < 62 or v > 138      # white text on the darkest reds / greens
                ax.text(j, i, f"{v:.0f}", ha="center", va="center", fontsize=8.5,
                        color="white" if dark_cell else "black")
    for side in ax.spines.values():
        side.set_visible(False)
    ax.tick_params(length=0)
    cbar = fig.colorbar(img, ax=ax, fraction=0.03, pad=0.02)
    cbar.set_label("% of target", color=GREY, fontsize=9); cbar.outline.set_visible(False)
    _title(fig, "Target attainment by region and week",
           "Green = above target, red = below target (100 = exactly on target)")
    return _save(fig, out_dir / "05_attainment_heatmap.png")


def make_all(kpis, out_dir):
    out_dir.mkdir(parents=True, exist_ok=True)
    funcs = [weekly_trend, region_vs_target, top_products, monthly_revenue, attainment_heatmap]
    return [f(kpis, out_dir) for f in funcs]
