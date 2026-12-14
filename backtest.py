"""Does the index carry any information about future S&P 500 returns?

Three tests:
  1. Forward SPY returns bucketed by zone (vs the unconditional average).
  2. Per-component rank correlation with forward returns -- which inputs
     actually earn their weight.
  3. Simple contrarian rule-based strategies vs buy & hold.

Signals use the close on day t; positions start on day t+1 (no lookahead).
Cash earns 0% in the strategies, which understates them slightly vs a real
T-bill sweep -- noted in the output.

Usage:
    python3 backtest.py
"""
from __future__ import annotations

import os

import numpy as np
import pandas as pd

import config
import data_sources
import index

HORIZONS = {"1m": 21, "3m": 63, "6m": 126, "12m": 252}
ZONE_ORDER = [label for _, label in config.ZONES]


def forward_returns(px: pd.Series) -> pd.DataFrame:
    return pd.DataFrame({k: px.shift(-h) / px - 1 for k, h in HORIZONS.items()})


def episodes(mask: pd.Series) -> int:
    """Number of distinct entries into a condition (overlapping daily
    forward returns overstate the real sample size; this is the honest n)."""
    return int((mask & ~mask.shift(1, fill_value=False)).sum())


def zone_table(hist: pd.DataFrame, fwd: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for z in ZONE_ORDER + ["All days"]:
        mask = hist["zone"] == z if z != "All days" else pd.Series(True, index=hist.index)
        row = {"zone": z, "days": int(mask.sum()), "episodes": episodes(mask) if z != "All days" else 1}
        for k in HORIZONS:
            r = fwd.loc[mask, k].dropna()
            row[f"{k}_mean"] = r.mean()
            row[f"{k}_hit"] = (r > 0).mean()
        rows.append(row)
    return pd.DataFrame(rows).set_index("zone")


def component_ic(hist: pd.DataFrame, fwd: pd.DataFrame) -> pd.DataFrame:
    """Spearman rank correlation of each score with forward returns. A
    contrarian gauge should show NEGATIVE values (greed -> lower returns)."""
    cols = list(config.WEIGHTS) + ["composite"]
    out = {}
    for k in HORIZONS:
        # Spearman = Pearson on ranks (avoids a scipy dependency)
        out[k] = {c: hist[c].rank().corr(fwd[k].rank()) for c in cols}
    return pd.DataFrame(out)


# ── Strategies ────────────────────────────────────────────────────────────

def hysteresis(score: pd.Series, enter_below: float, exit_above: float, start_in: bool) -> pd.Series:
    """1 = long SPY, 0 = cash. Enter when score < enter_below, exit when
    score > exit_above, otherwise keep the previous state."""
    state, pos = start_in, []
    for v in score.values:
        if not state and v < enter_below:
            state = True
        elif state and v > exit_above:
            state = False
        pos.append(1.0 if state else 0.0)
    return pd.Series(pos, index=score.index)


def stats(daily_ret: pd.Series, position: pd.Series | None = None) -> dict:
    eq = (1 + daily_ret).cumprod()
    years = len(daily_ret) / 252
    dd = eq / eq.cummax() - 1
    vol = daily_ret.std() * np.sqrt(252)
    out = {
        "CAGR": eq.iloc[-1] ** (1 / years) - 1,
        "Vol": vol,
        "Sharpe": (daily_ret.mean() * 252) / vol if vol > 0 else np.nan,
        "MaxDD": dd.min(),
        "Exposure": 1.0 if position is None else position.mean(),
        "Trades": 0 if position is None else int((position.diff().abs() > 0).sum()),
    }
    return out


def strategy_returns(hist: pd.DataFrame, spy: pd.Series) -> dict[str, tuple[pd.Series, pd.Series | None]]:
    """name -> (daily return, held position or None for buy & hold)."""
    spy_ret = spy.pct_change().reindex(hist.index).fillna(0)
    s = hist["composite"]
    rules = {
        "Buy & hold SPY": None,
        # Pure Buffett: only own stocks after real fear, sell into real greed.
        "Contrarian (in <25, out >75)": hysteresis(s, 25, 75, start_in=False),
        # Mostly invested, but step aside in extreme greed.
        "Avoid greed (out >75, back <50)": hysteresis(s, 50, 75, start_in=True),
        # Mostly invested, buy every fear dip, exit only on extreme greed.
        "Fear-buyer (in <45, out >80)": hysteresis(s, 45, 80, start_in=False),
    }
    out = {}
    for name, pos in rules.items():
        if pos is None:
            out[name] = (spy_ret, None)
        else:
            held = pos.shift(1).fillna(0)          # trade on next day's close
            out[name] = (spy_ret * held, held)
    return out


def strategies(hist: pd.DataFrame, spy: pd.Series) -> pd.DataFrame:
    rows = {name: stats(ret, held) for name, (ret, held) in strategy_returns(hist, spy).items()}
    return pd.DataFrame(rows).T


def subperiods(hist: pd.DataFrame, spy: pd.Series, splits: list[str]) -> dict[str, pd.DataFrame]:
    edges = [hist.index[0]] + [pd.Timestamp(d) for d in splits] + [hist.index[-1]]
    out = {}
    for a, b in zip(edges[:-1], edges[1:]):
        h = hist.loc[a:b]
        out[f"{a.date()} → {b.date()}"] = strategies(h, spy)
    return out


def main() -> None:
    pd.set_option("display.width", 200)
    pd.set_option("display.max_columns", 20)
    os.makedirs(config.BACKTEST_DIR, exist_ok=True)

    closes, fred = data_sources.load_all()
    hist = index.compute(closes, fred)
    spy = closes["SPY"]
    fwd = forward_returns(spy).reindex(hist.index)

    print(f"Sample: {hist.index[0].date()} → {hist.index[-1].date()} ({len(hist)} trading days)\n")

    zt = zone_table(hist, fwd)
    print("── 1. Forward SPY total return by zone ──")
    fmt = zt.copy()
    for c in fmt.columns:
        if c.endswith(("_mean", "_hit")):
            fmt[c] = fmt[c].map(lambda x: f"{x:.1%}" if pd.notna(x) else "")
    print(fmt.to_string(), "\n")

    ic = component_ic(hist, fwd)
    print("── 2. Rank correlation of each score with forward return ──")
    print("   (negative = contrarian signal works: greed → lower returns)")
    print(ic.round(3).to_string(), "\n")

    st = strategies(hist, spy)
    print("── 3. Strategies (cash = 0%) ──")
    print(_fmt_stats(st), "\n")

    for label, df in subperiods(hist, spy, ["2013-01-01", "2020-01-01"]).items():
        print(f"   {label}")
        print(_fmt_stats(df), "\n")

    zt.to_csv(os.path.join(config.BACKTEST_DIR, "zone_forward_returns.csv"))
    ic.to_csv(os.path.join(config.BACKTEST_DIR, "component_ic.csv"))
    st.to_csv(os.path.join(config.BACKTEST_DIR, "strategies.csv"))
    print(f"Saved tables to {config.BACKTEST_DIR}/")


def _fmt_stats(df: pd.DataFrame) -> str:
    f = df.copy()
    for c in ["CAGR", "Vol", "MaxDD", "Exposure"]:
        f[c] = f[c].map(lambda x: f"{x:.1%}")
    f["Sharpe"] = f["Sharpe"].map(lambda x: f"{x:.2f}")
    f["Trades"] = f["Trades"].astype(int)
    return f.to_string()


if __name__ == "__main__":
    main()
