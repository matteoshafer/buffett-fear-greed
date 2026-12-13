"""Component scores and the composite Buffett Fear & Greed index.

Every raw component is oriented so that HIGHER = MORE GREED, then scored as
its percentile rank against its own trailing history. Percentiles are used
instead of z-scores so fat-tailed inputs (VIX spikes, credit blowouts) can't
dominate the composite, and so every component lives on the same 0-100 scale.
All windows look backward only, so the same function feeds both the live
run and the backtest without lookahead.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

import config


def rolling_percentile(s: pd.Series, window: int = config.PERCENTILE_WINDOW,
                       min_periods: int = config.PERCENTILE_MIN_PERIODS) -> pd.Series:
    """Percentile (0-100) of each value within its trailing window."""
    return s.rolling(window, min_periods=min_periods).rank(pct=True) * 100


# ── Raw components (higher = greedier) ─────────────────────────────────────

def raw_components(closes: pd.DataFrame, fred: dict[str, pd.Series]) -> pd.DataFrame:
    spx, vix, vix3m = closes["^GSPC"], closes["^VIX"], closes["^VIX3M"]
    spy, tlt, hyg, ief, rsp = (closes[t] for t in ["SPY", "TLT", "HYG", "IEF", "RSP"])

    baa = fred["baa_spread"].reindex(closes.index, method="ffill")

    raw = pd.DataFrame(index=closes.index)
    raw["momentum"] = spx / spx.rolling(125).mean() - 1
    raw["volatility"] = -(vix / vix.rolling(50).mean() - 1)
    raw["vol_term"] = -(vix / vix3m)
    raw["credit"] = -(baa - baa.rolling(252).mean())
    raw["junk_demand"] = hyg.pct_change(20) - ief.pct_change(20)
    raw["safe_haven"] = spy.pct_change(20) - tlt.pct_change(20)
    raw["breadth"] = rsp.pct_change(50) - spy.pct_change(50)
    return raw


# ── Buffett Indicator (market cap / GDP) ──────────────────────────────────

def buffett_quarterly(fred: dict[str, pd.Series]) -> pd.DataFrame:
    """Quarterly corporate-equity market value / GDP, with the date each
    quarter's value actually became public."""
    equity_bn = fred["corp_equity"] / 1000.0          # $mm -> $bn
    q = pd.concat([equity_bn, fred["gdp"]], axis=1, keys=["equity", "gdp"]).dropna()
    q["ratio"] = q["equity"] / q["gdp"]
    q["quarter_end"] = q.index + pd.offsets.QuarterEnd(0)
    q["known_on"] = q["quarter_end"] + pd.Timedelta(days=config.Z1_PUBLICATION_LAG_DAYS)
    return q


def buffett_daily(fred: dict[str, pd.Series], spx: pd.Series) -> pd.DataFrame:
    """Daily estimate of the Buffett Indicator: the latest *published* quarter,
    rolled forward with the S&P 500 since that quarter ended. Scored as its
    percentile against every quarter published so far (history from 1947)."""
    q = buffett_quarterly(fred)
    out = pd.DataFrame(index=spx.index, columns=["buffett_ratio", "buffett"], dtype=float)

    known_dates = q["known_on"].values
    for i, day in enumerate(spx.index):
        n_known = int(np.searchsorted(known_dates, np.datetime64(day), side="right"))
        if n_known < config.BUFFETT_MIN_PERIODS:
            continue
        last = q.iloc[n_known - 1]
        spx_at_qend = spx.asof(last["quarter_end"])
        if pd.isna(spx_at_qend):
            continue
        est = last["ratio"] * spx.iloc[i] / spx_at_qend
        history = q["ratio"].values[:n_known]
        out.iloc[i] = [est, (history < est).mean() * 100]
    return out


# ── Composite ─────────────────────────────────────────────────────────────

def zone(score: float) -> str:
    if pd.isna(score):
        return "n/a"
    for upper, label in config.ZONES:
        if score < upper:
            return label
    return config.ZONES[-1][1]


def compute(closes: pd.DataFrame, fred: dict[str, pd.Series],
            min_components: int = 5) -> pd.DataFrame:
    """Full daily history: one 0-100 score per component, plus the composite."""
    scores = raw_components(closes, fred).apply(rolling_percentile)
    b = buffett_daily(fred, closes["^GSPC"])
    scores["buffett"] = b["buffett"]

    weights = pd.Series(config.WEIGHTS)
    cols = [c for c in weights.index if c in scores.columns]
    w = scores[cols].notna() * weights[cols]
    composite = (scores[cols].fillna(0) * w).sum(axis=1) / w.sum(axis=1)
    composite[scores[cols].notna().sum(axis=1) < min_components] = np.nan

    out = scores[cols].copy()
    out["buffett_ratio"] = b["buffett_ratio"]
    out["fear_gauge"] = scores[config.FEAR_COMPONENTS].mean(axis=1)
    out["trend_gauge"] = scores[config.TREND_COMPONENTS].mean(axis=1)
    out["composite"] = composite
    out["zone"] = composite.map(zone)
    out["spx"] = closes["^GSPC"]
    return out.dropna(subset=["composite"])
