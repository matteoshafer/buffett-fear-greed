# Buffett Fear & Greed

A homemade market fear & greed index (0 = extreme fear, 100 = extreme greed)
with daily alerts and a backtest. Named for Buffett's "be fearful when others
are greedy." It includes the actual **Buffett Indicator** (market cap / GDP)
as one of its inputs.

Alerts only for now. Trading waits on a backtest that holds up (see Results).

## Components

Each input is turned into a 0–100 score: its percentile against its own trailing
3-year history (the Buffett Indicator is ranked against all quarters back to 1947).
Every input is oriented so that higher means greedier. All windows look backward
only, so the live run and the backtest share one code path with no lookahead.

| Component | Raw signal | Source |
|---|---|---|
| momentum | S&P 500 / 125d SMA − 1 | Yahoo `^GSPC` |
| volatility | −(VIX / 50d avg − 1) | Yahoo `^VIX` |
| vol_term | −(VIX / VIX3M) | Yahoo |
| credit | −(Baa−10y spread − 1y avg) | FRED `BAA10Y` |
| junk_demand | HYG − IEF, 20d return | Yahoo |
| safe_haven | SPY − TLT, 20d return | Yahoo |
| breadth | RSP − SPY, 50d return | Yahoo |
| buffett | corporate equity mkt value / GDP | FRED `NCBEILQ027S`, `GDP` |

The Buffett Indicator is quarterly. Each quarter counts as known only 75 days after
quarter end (when the Fed publishes Z.1), and it's rolled forward daily with the
S&P 500 in between. The composite is the weighted mean of whichever components
have a score that day (weights live in `config.py`).

Alerts also show alternative.me's **crypto** Fear & Greed as an outside reference.
CNN's index isn't used because its endpoint blocks automated requests.

## Usage

```bash
python3 -m venv venv && source venv/bin/activate && pip install -r requirements.txt
cp .env.example .env        # optional: Telegram token/chat id (can reuse signal-scanner-bot's)
python3 live.py --send      # compute + force-send today's summary
python3 backtest.py         # full backtest, tables saved to data/backtest/
```

Cron (weekdays after the close):

```
30 17 * * 1-5 /Users/matteoshafer/buffett-fear-greed/run_daily.sh
```

Alerts fire on a zone change or a move of ≥10 points in a day, at most once per date.
Set `ALERT_ALWAYS_SEND_DAILY = True` to get a summary every day.

## Results (2003-08 → 2026-12, 5,862 days)

**As built, the composite has no edge.** Its rank correlation with forward SPY
returns is about 0 at every horizon (−0.06 at 1m, −0.01 at 3m, +0.02 at 6m,
−0.00 at 12m). None of the contrarian rules beats buy & hold on CAGR or Sharpe,
in the full sample or in any sub-period:

| Strategy | CAGR | Sharpe | MaxDD | Exposure |
|---|---|---|---|---|
| Buy & hold SPY | 10.8% | 0.64 | −55% | 100% |
| Contrarian (in <25, out >75) | 3.2% | 0.29 | −50% | 32% |
| Avoid greed (out >75, back <50) | 8.9% | 0.58 | −54% | 75% |
| Fear-buyer (in <45, out >80) | 8.3% | 0.54 | −55% | 77% |

Extreme Fear did come before better 1-month returns (+2.1% vs +1.0% on average,
59 episodes). But Extreme Greed came before the *best* 12-month returns
(+15.2%, 95% positive), because greed regimes tend to persist.

**Why it washes out:** the components disagree about direction.

- Contrarian (greed → lower returns): `vol_term` (−0.13 at 3m), `buffett`,
  `safe_haven`, `volatility`
- Trend-confirming (greed → higher returns): `credit` (+0.19 at 6m),
  `breadth` (+0.16 at 3m)

Averaging them together cancels the signal. A likely next step is to split them
into a contrarian "fear" gauge and a "trend health" filter, e.g. buy fear only
while credit isn't deteriorating. That has to be tested walk-forward, since the
split was chosen after looking at this sample.
