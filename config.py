"""All configurable settings for the Buffett Fear & Greed index."""

# ── Scoring ───────────────────────────────────────────────────────────────
# Each component is scored 0-100 as its percentile rank against its own
# trailing history (no lookahead). 0 = extreme fear, 100 = extreme greed.

PERCENTILE_WINDOW = 756          # ~3 trading years for the fast "mood" inputs
PERCENTILE_MIN_PERIODS = 252     # need at least 1 year before a score is valid

# Buffett indicator moves over decades, so it's ranked against the full
# expanding history (back to 1947) instead of a 3y window.
BUFFETT_MIN_PERIODS = 40         # quarters

# Fed Z.1 (market value of corporate equities) is published ~10 weeks after
# quarter end. Only treat a quarter as known after this lag, and roll it
# forward daily with the S&P 500 in between.
Z1_PUBLICATION_LAG_DAYS = 75

# ── Component weights (the "mood" layer) ──────────────────────────────────
# name -> weight. Composite = weighted mean of the components that have a
# score that day, so a missing source doesn't break the index.

WEIGHTS = {
    "momentum":    1.0,   # S&P 500 vs its 125-day average
    "volatility":  1.0,   # VIX vs its 50-day average (inverted)
    "vol_term":    1.0,   # VIX / VIX3M term structure (inverted)
    "credit":      1.0,   # Baa-Treasury spread vs its 1y average (inverted)
    "junk_demand": 1.0,   # HYG vs IEF 20-day relative return
    "safe_haven":  1.0,   # SPY vs TLT 20-day relative return
    "breadth":     1.0,   # equal-weight (RSP) vs cap-weight (SPY), 50 days
    "buffett":     1.0,   # market cap / GDP (the actual Buffett Indicator)
}

# ── Split gauges ──────────────────────────────────────────────────────────
# The first backtest showed the components disagree on direction, so the
# composite cancels out. These two gauges keep them apart:
#   fear gauge  -- inputs where greed has preceded LOWER returns (contrarian)
#   trend gauge -- inputs where "greed" has preceded HIGHER returns (healthy
#                  credit and broad participation confirm the trend)
# NOTE: this grouping was chosen from the 2003-2026 full-sample correlations,
# so backtests of it are in-sample. walkforward.py re-derives the grouping
# each year from past data only -- trust that one instead.

FEAR_COMPONENTS = ["vol_term", "volatility", "safe_haven", "buffett"]
TREND_COMPONENTS = ["credit", "breadth"]

# Walk-forward: refit component signs/weights once a year, using only data
# whose forward returns had fully resolved by the refit date.
WF_HORIZON = 63                  # forward-return horizon the weights target
WF_MIN_TRAIN_DAYS = 756          # ~3 years of scores before the first refit

# ── Zones (same bands CNN uses) ───────────────────────────────────────────

ZONES = [
    (25,  "Extreme Fear"),
    (45,  "Fear"),
    (55,  "Neutral"),
    (75,  "Greed"),
    (101, "Extreme Greed"),
]

# ── Alerts ────────────────────────────────────────────────────────────────

ALERT_ON_ZONE_CHANGE = True
ALERT_DAILY_MOVE = 10.0          # alert if the composite moves >= this many points in a day
ALERT_ALWAYS_SEND_DAILY = False  # True = send a summary every run, not just on events

# ── Data ──────────────────────────────────────────────────────────────────

FRED_SERIES = {
    "baa_spread": "BAA10Y",
    "corp_equity": "NCBEILQ027S",   # $ millions, quarterly
    "gdp":        "GDP",             # $ billions, SAAR, quarterly
}

YF_TICKERS = ["^GSPC", "^VIX", "^VIX3M", "SPY", "TLT", "HYG", "IEF", "RSP"]

HISTORY_START = "2000-01-01"
CACHE_DIR = "data/cache"
CACHE_MAX_AGE_HOURS = 12

HISTORY_PATH = "data/index_history.csv"
ALERT_STATE_PATH = "data/alert_state.json"
BACKTEST_DIR = "data/backtest"
