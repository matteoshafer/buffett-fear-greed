"""Out-of-sample test of the split-gauge idea.

The split in config.py (FEAR_COMPONENTS vs TREND_COMPONENTS) was picked by
looking at full-sample correlations, so backtesting it directly is
in-sample. Here the split is re-derived every January from past data only:

  1. On each refit date, take every component's rank correlation (IC) with
     WF_HORIZON-day forward SPY returns, using only rows whose forward
     return had fully resolved by that date (no overlap leakage).
  2. For the next year, the "edge" score is the IC-weighted sum of
     (score - 50): a contrarian component (IC < 0) counts against greed, a
     trend component (IC > 0) counts for it. Positive edge = favorable.
  3. Strategy: long SPY when edge > 0, cash otherwise, trading on the next
     close.

The fixed in-sample split is reported next to it so you can see how much
of its performance survives once hindsight is removed.

Usage:
    python3 walkforward.py
"""
from __future__ import annotations

import os

import numpy as np
import pandas as pd

import backtest
import config
import data_sources
import index


def _ic(x: pd.Series, y: pd.Series) -> float:
    m = x.notna() & y.notna()
    if m.sum() < 100:
        return np.nan
    return x[m].rank().corr(y[m].rank())


def walk_forward(hist: pd.DataFrame, fwd: pd.Series) -> tuple[pd.Series, pd.DataFrame]:
    comps = list(config.WEIGHTS)
    h = config.WF_HORIZON
    dates = hist.index
    first_fit = dates[0] + pd.Timedelta(days=int(config.WF_MIN_TRAIN_DAYS * 365 / 252))
    refits = [d for d in pd.date_range(first_fit, dates[-1], freq="YS") if d > first_fit]

    edge = pd.Series(np.nan, index=dates)
    weights_log = {}
    for i, fit_date in enumerate(refits):
        pos = dates.searchsorted(fit_date)
        train_end = pos - h                   # forward returns resolved before fit_date
        if train_end <= 0:
            continue
        train = hist.iloc[:train_end]
        ics = pd.Series({c: _ic(train[c], fwd.iloc[:train_end]) for c in comps}).dropna()
        weights_log[fit_date.date()] = ics

        nxt = refits[i + 1] if i + 1 < len(refits) else dates[-1] + pd.Timedelta(days=1)
        window = (dates >= fit_date) & (dates < nxt)
        sc = hist.loc[window, ics.index] - 50
        w = ics / ics.abs().sum()
        edge[window] = (sc.fillna(0) * w).sum(axis=1)
    return edge.dropna(), pd.DataFrame(weights_log).T


def main() -> None:
    pd.set_option("display.width", 200)
    pd.set_option("display.max_columns", 20)

    closes, fred = data_sources.load_all()
    hist = index.compute(closes, fred)
    spy = closes["SPY"]
    fwd = backtest.forward_returns(spy).reindex(hist.index)
    fwd_h = (spy.shift(-config.WF_HORIZON) / spy - 1).reindex(hist.index)

    edge, wlog = walk_forward(hist, fwd_h)
    oos = hist.loc[edge.index]
    spy_ret = spy.pct_change().reindex(oos.index).fillna(0)
    print(f"Out-of-sample: {edge.index[0].date()} → {edge.index[-1].date()} ({len(edge)} days)\n")

    print("── Component IC used at each refit (sign decides fear vs trend) ──")
    print(wlog.round(3).to_string(), "\n")

    print("── Out-of-sample predictive power (rank corr with forward SPY) ──")
    ic_rows = {
        "walk-forward edge": {k: _ic(edge, fwd.loc[edge.index, k]) for k in backtest.HORIZONS},
        "composite (orig)": {k: _ic(oos["composite"], fwd.loc[edge.index, k]) for k in backtest.HORIZONS},
        "fear gauge (fixed)": {k: _ic(oos["fear_gauge"], fwd.loc[edge.index, k]) for k in backtest.HORIZONS},
        "trend gauge (fixed)": {k: _ic(oos["trend_gauge"], fwd.loc[edge.index, k]) for k in backtest.HORIZONS},
    }
    print("   walk-forward edge: positive = works. fear gauge: negative = works.")
    print(pd.DataFrame(ic_rows).T.round(3).to_string(), "\n")

    # Fixed in-sample split rule: stay long, but step aside when the market
    # is complacent (fear gauge > 75) AND the trend is weakening (< 50).
    fixed_out = (oos["fear_gauge"] > 75) & (oos["trend_gauge"] < 50)
    positions = {
        "Walk-forward (long if edge>0)": (edge > 0).astype(float),
        "Fixed split [IN-SAMPLE]": (~fixed_out).astype(float),
    }
    rows = {"Buy & hold SPY": backtest.stats(spy_ret)}
    for name, pos in positions.items():
        held = pos.shift(1).fillna(0)
        rows[name] = backtest.stats(spy_ret * held, held)
    st = pd.DataFrame(rows).T
    print("── Strategies, out-of-sample period (cash = 0%) ──")
    print(backtest._fmt_stats(st), "\n")

    cur = hist.iloc[-1]
    print(f"Today: edge {edge.iloc[-1]:+.1f} → {'LONG' if edge.iloc[-1] > 0 else 'CASH'} · "
          f"fear gauge {cur['fear_gauge']:.0f} · trend gauge {cur['trend_gauge']:.0f}")

    os.makedirs(config.BACKTEST_DIR, exist_ok=True)
    wlog.to_csv(os.path.join(config.BACKTEST_DIR, "walkforward_weights.csv"))
    st.to_csv(os.path.join(config.BACKTEST_DIR, "walkforward_strategies.csv"))
    pd.DataFrame(ic_rows).T.to_csv(os.path.join(config.BACKTEST_DIR, "walkforward_ic.csv"))
    print(f"Saved tables to {config.BACKTEST_DIR}/")


if __name__ == "__main__":
    main()
