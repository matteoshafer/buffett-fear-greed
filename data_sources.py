"""Raw data: FRED (no API key, fredgraph CSV endpoint) and yfinance daily
closes, both cached to data/cache/ so repeated runs don't hammer either."""
from __future__ import annotations

import io
import os
import time

import pandas as pd
import requests
import yfinance as yf

import config

FRED_CSV = "https://fred.stlouisfed.org/graph/fredgraph.csv?id={series}"
CRYPTO_FNG = "https://api.alternative.me/fng/?limit=1"

os.makedirs(config.CACHE_DIR, exist_ok=True)


def _fresh(path: str) -> bool:
    if not os.path.exists(path):
        return False
    return (time.time() - os.path.getmtime(path)) / 3600 < config.CACHE_MAX_AGE_HOURS


def fred_series(series_id: str, use_cache: bool = True) -> pd.Series:
    path = os.path.join(config.CACHE_DIR, f"fred_{series_id}.csv")
    if use_cache and _fresh(path):
        df = pd.read_csv(path, index_col=0, parse_dates=True)
    else:
        r = requests.get(FRED_CSV.format(series=series_id), timeout=30)
        r.raise_for_status()
        df = pd.read_csv(io.StringIO(r.text), index_col=0, parse_dates=True)
        df.to_csv(path)
    # FRED marks missing days with "." -> coerce to NaN
    return pd.to_numeric(df.iloc[:, 0], errors="coerce").dropna().rename(series_id)


def yf_closes(tickers: list[str] | None = None, use_cache: bool = True) -> pd.DataFrame:
    """Daily closes (auto-adjusted, so ETF closes include distributions)."""
    tickers = tickers or config.YF_TICKERS
    path = os.path.join(config.CACHE_DIR, "yf_closes.csv")
    if use_cache and _fresh(path):
        cached = pd.read_csv(path, index_col=0, parse_dates=True)
        if set(tickers) <= set(cached.columns):
            return cached[tickers]

    raw = yf.download(tickers, start=config.HISTORY_START, interval="1d",
                      auto_adjust=True, progress=False)
    closes = raw["Close"][tickers].copy()
    closes.index = pd.to_datetime(closes.index).tz_localize(None)
    closes.index.name = "date"
    # ^VIX sometimes prints on exchange holidays; keep only S&P trading days
    # and bridge 1-2 day gaps so pct_change/rolling windows don't go NaN.
    closes = closes[closes["^GSPC"].notna()].ffill(limit=2)
    closes.to_csv(path)
    return closes


def crypto_fear_greed() -> dict | None:
    """alternative.me's crypto Fear & Greed, reported alongside ours as an
    outside reference. Not part of the composite (different asset class)."""
    try:
        r = requests.get(CRYPTO_FNG, timeout=15)
        r.raise_for_status()
        d = r.json()["data"][0]
        return {"value": int(d["value"]), "label": d["value_classification"]}
    except Exception as e:
        print(f"[data] crypto F&G unavailable: {e}")
        return None


def load_all(use_cache: bool = True) -> tuple[pd.DataFrame, dict[str, pd.Series]]:
    closes = yf_closes(use_cache=use_cache)
    fred = {k: fred_series(v, use_cache=use_cache) for k, v in config.FRED_SERIES.items()}
    return closes, fred
