"""Static PNG charts for the README and Telegram alerts.

    today.png       current reading on the 0-100 fear/greed scale
    components.png  each input's score today, fear gauge vs trend gauge
    history.png     S&P 500 (top) and the index with its zones (bottom)
    zones.png       average forward SPY return after each zone
    backtest.png    growth of $1: buy & hold vs the contrarian rules

Colors: diverging red (fear) <-> blue (greed) with a gray neutral, and the
zone name is always printed so meaning never depends on color alone.

Usage:
    python3 charts.py           # writes charts/*.png
"""
from __future__ import annotations

import os

import matplotlib

matplotlib.use("Agg")
import matplotlib.dates as mdates  # noqa: E402
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import alerts  # noqa: E402
import backtest  # noqa: E402
import config  # noqa: E402
import data_sources  # noqa: E402
import index  # noqa: E402

CHART_DIR = "charts"

SURFACE = "#fcfcfb"
INK = "#0b0b0b"
INK_2 = "#52514e"
INK_3 = "#8a8984"
GRID = "#e6e5e1"
SERIES = ["#2a78d6", "#eb6834", "#1baf7a", "#eda100"]   # categorical slots 1-4

# Diverging: fear (red) -> neutral gray -> greed (blue), one step per zone.
ZONE_COLORS = {
    "Extreme Fear":  "#d03b3b",
    "Fear":          "#ee9a99",
    "Neutral":       "#f0efec",
    "Greed":         "#86b6ef",
    "Extreme Greed": "#2a78d6",
}
FEAR, GREED = "#d03b3b", "#2a78d6"

plt.rcParams.update({
    "figure.facecolor": SURFACE, "axes.facecolor": SURFACE, "savefig.facecolor": SURFACE,
    "font.size": 10, "text.color": INK, "axes.labelcolor": INK_2,
    "axes.edgecolor": GRID, "xtick.color": INK_2, "ytick.color": INK_2,
    "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "axes.axisbelow": True, "grid.color": GRID, "grid.linewidth": 0.8,
    "axes.titleweight": "bold", "axes.titlesize": 12, "axes.titlelocation": "left",
    "legend.frameon": False,
})


def _zone_bounds() -> list[tuple[float, float, str]]:
    lo, out = 0, []
    for upper, label in config.ZONES:
        out.append((lo, min(upper, 100), label))
        lo = upper
    return out


def _save(fig, name: str) -> str:
    os.makedirs(CHART_DIR, exist_ok=True)
    path = os.path.join(CHART_DIR, name)
    fig.savefig(path, dpi=160, bbox_inches="tight")
    plt.close(fig)
    return path


# ── Charts ────────────────────────────────────────────────────────────────

def today_gauge(hist: pd.DataFrame) -> str:
    t = hist.iloc[-1]
    score = t["composite"]
    fig, ax = plt.subplots(figsize=(8, 2.2))
    ax.grid(False)
    for lo, hi, label in _zone_bounds():
        ax.barh(0, hi - lo - 0.6, left=lo + 0.3, height=0.5, color=ZONE_COLORS[label])
        ax.text((lo + hi) / 2, -0.48, label, ha="center", va="top", fontsize=8.5, color=INK_2)
    ax.plot([score], [0.42], marker="v", markersize=14, color=INK, clip_on=False)

    def _past(n):
        return hist["composite"].iloc[-1 - n] if len(hist) > n else np.nan
    placed = []
    for n, lab in [(5, "1w ago"), (21, "1m ago")]:
        v = _past(n)
        if pd.notna(v):
            ax.plot([v], [0], marker="o", markersize=8, color=SURFACE, markeredgecolor=INK_2,
                     markeredgewidth=1.5)
            y = 0.62 if any(abs(v - p) < 9 for p in placed) else 0.36
            ax.text(v, y, lab, ha="center", va="bottom", fontsize=7.5, color=INK_3)
            placed.append(v)

    ax.set_xlim(0, 100)
    ax.set_ylim(-0.9, 0.9)
    ax.set_yticks([])
    ax.set_xticks([0, 25, 45, 55, 75, 100])
    ax.tick_params(axis="x", length=0, labelsize=8, colors=INK_3)
    for s in ax.spines.values():
        s.set_visible(False)
    date = hist.index[-1].strftime("%b %d, %Y")
    fig.suptitle(f"Buffett Fear & Greed: {score:.0f} · {t['zone']}", x=0.125, ha="left",
                 fontsize=15, fontweight="bold", y=1.12)
    fig.text(0.125, 0.98, f"As of {date} close · fear gauge {t['fear_gauge']:.0f} · "
             f"trend gauge {t['trend_gauge']:.0f}", fontsize=9, color=INK_2)
    return _save(fig, "today.png")


def components_today(hist: pd.DataFrame) -> str:
    t = hist.iloc[-1]
    groups = [("Fear gauge (contrarian)", config.FEAR_COMPONENTS),
              ("Trend gauge (confirming)", config.TREND_COMPONENTS),
              ("Other inputs", [c for c in config.WEIGHTS
                                if c not in config.FEAR_COMPONENTS + config.TREND_COMPONENTS])]
    rows = []  # (label, value or None for a group header)
    for title, cols in groups:
        rows.append((title, None))
        rows += [(alerts.LABELS[c], t[c]) for c in cols]

    fig, ax = plt.subplots(figsize=(8, 0.36 * len(rows) + 0.9))
    ax.grid(axis="y", visible=False)
    y = np.arange(len(rows))[::-1]
    for yi, (label, v) in zip(y, rows):
        if v is None:
            ax.text(-1, yi, label, ha="right", va="center", fontsize=9.5, fontweight="bold")
            continue
        ax.text(-1, yi, label, ha="right", va="center", fontsize=9, color=INK_2)
        if pd.isna(v):
            ax.text(51, yi, "n/a", va="center", fontsize=8.5, color=INK_3)
            continue
        ax.barh(yi, v - 50, left=50, height=0.55, color=GREED if v >= 50 else FEAR)
        inside = abs(v - 50) > 12
        up = v >= 50
        ax.text(v + (-1.5 if inside else 1.5) * (1 if up else -1), yi, f"{v:.0f}", va="center",
                ha=("right" if up else "left") if inside else ("left" if up else "right"),
                fontsize=8.5, color=SURFACE if inside else INK,
                fontweight="bold" if inside else "normal")
    ax.axvline(50, color=INK_3, linewidth=1)
    ax.set_xlim(0, 100)
    ax.set_yticks([])
    ax.set_xticks([0, 25, 50, 75, 100])
    ax.set_xticklabels(["0\nextreme fear", "25", "50\nneutral", "75", "100\nextreme greed"],
                       fontsize=8)
    ax.spines["left"].set_visible(False)
    ax.set_title(f"What's driving it · {hist.index[-1].strftime('%b %d, %Y')}", pad=10)
    return _save(fig, "components.png")


def history(hist: pd.DataFrame, years: int = 3) -> str:
    h = hist[hist.index >= hist.index[-1] - pd.DateOffset(years=years)]
    fig, (ax1, ax2) = plt.subplots(2, 1, figsize=(10, 6), sharex=True,
                                   gridspec_kw={"height_ratios": [1, 1.4], "hspace": 0.12})
    ax1.plot(h.index, h["spx"], color=INK, linewidth=1.6)
    ax1.set_title(f"S&P 500 · last {years} years")
    ax1.yaxis.set_major_formatter(matplotlib.ticker.StrMethodFormatter("{x:,.0f}"))

    for lo, hi, label in _zone_bounds():
        ax2.axhspan(lo, hi, color=ZONE_COLORS[label], alpha=0.28, linewidth=0)
    ax2.plot(h.index, h["composite"], color=INK, linewidth=1.4)
    last = h["composite"].iloc[-1]
    ax2.plot(h.index[-1], last, marker="o", markersize=8, color=INK,
             markeredgecolor=SURFACE, markeredgewidth=2)
    ax2.annotate(f"{last:.0f}", (h.index[-1], last), xytext=(8, 0), textcoords="offset points",
                 va="center", fontsize=9, fontweight="bold")
    ax2.set_ylim(0, 100)
    bounds = _zone_bounds()
    ax2.set_yticks([(lo + hi) / 2 for lo, hi, _ in bounds])
    ax2.set_yticklabels([label for _, _, label in bounds], fontsize=8)
    ax2.tick_params(axis="y", length=0)
    ax2.grid(axis="y", visible=False)
    ax2.set_title("Buffett Fear & Greed index", pad=6)
    ax2.xaxis.set_major_locator(mdates.MonthLocator(bymonth=[1, 7]))
    ax2.xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))
    ax2.grid(axis="x", visible=False)
    ax1.grid(axis="x", visible=False)
    return _save(fig, "history.png")


def zone_returns(zt: pd.DataFrame) -> str:
    zones = [label for _, label in config.ZONES]
    fig, axes = plt.subplots(1, 2, figsize=(10, 3.6))
    for ax, k, title in [(axes[0], "1m", "Next 1 month"), (axes[1], "12m", "Next 12 months")]:
        vals = zt.loc[zones, f"{k}_mean"] * 100
        x = np.arange(len(zones))
        ax.bar(x, vals, width=0.62, color=[ZONE_COLORS[z] for z in zones],
               edgecolor=[INK_3 if z == "Neutral" else ZONE_COLORS[z] for z in zones], linewidth=0.8)
        avg = zt.loc["All days", f"{k}_mean"] * 100
        ax.axhline(avg, color=INK_2, linewidth=1, linestyle=(0, (4, 3)))
        for xi, v in zip(x, vals):
            ax.text(xi, v, f"{v:.1f}%", ha="center", va="bottom", fontsize=8.5)
        ax.set_xticks(x)
        ax.set_xticklabels([z.replace(" ", "\n") for z in zones], fontsize=8.5)
        ax.set_ylim(0, max(vals.max(), avg) * 1.22)
        ax.yaxis.set_major_formatter(matplotlib.ticker.StrMethodFormatter(
            "{x:.1f}%" if k == "1m" else "{x:.0f}%"))
        if k == "12m":
            ax.yaxis.set_major_locator(matplotlib.ticker.MultipleLocator(4))
        ax.grid(axis="x", visible=False)
        ax.set_title(f"{title} · dashed = all days ({avg:.1f}%)", fontsize=10.5)
    fig.suptitle("Average SPY return after each zone (2003–today)", x=0.07, ha="left",
                 fontweight="bold", fontsize=12, y=1.02)
    fig.tight_layout()
    return _save(fig, "zones.png")


def backtest_equity(hist: pd.DataFrame, spy: pd.Series) -> str:
    fig, ax = plt.subplots(figsize=(10, 4.8))
    curves = backtest.strategy_returns(hist, spy)
    ends = []
    for (name, (ret, _)), color in zip(curves.items(), SERIES):
        eq = (1 + ret).cumprod()
        lw = 2.2 if name.startswith("Buy") else 1.6
        ax.plot(eq.index, eq, color=color, linewidth=lw, label=name)
        ends.append((eq.iloc[-1], name.split(" (")[0], color))
    ax.set_yscale("log")
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"${v:,.0f}"))
    ax.yaxis.set_minor_formatter(matplotlib.ticker.NullFormatter())
    # direct labels at the right edge, nudged apart so they don't collide
    ends.sort()
    last_y = 0
    for v, short, color in ends:
        y = max(v, last_y * 1.12) if last_y else v
        ax.annotate(f"{short}  ${v:.1f}", (hist.index[-1], y), xytext=(6, 0),
                    textcoords="offset points", va="center", fontsize=8.5, color=INK)
        last_y = y
    ax.legend(loc="upper left", fontsize=8.5)
    ax.grid(axis="x", visible=False)
    ax.set_title("Growth of $1 · buy & hold vs fear/greed rules (cash earns 0%)")
    return _save(fig, "backtest.png")


def render_all(hist: pd.DataFrame | None = None, closes: pd.DataFrame | None = None,
               include_backtest: bool = True) -> list[str]:
    if hist is None or closes is None:
        closes, fred = data_sources.load_all()
        hist = index.compute(closes, fred)
    paths = [today_gauge(hist), components_today(hist), history(hist)]
    if include_backtest:
        spy = closes["SPY"]
        fwd = backtest.forward_returns(spy).reindex(hist.index)
        paths += [zone_returns(backtest.zone_table(hist, fwd)), backtest_equity(hist, spy)]
    return paths


if __name__ == "__main__":
    for p in render_all():
        print(f"[charts] wrote {p}")
