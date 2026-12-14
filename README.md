# Buffett Fear & Greed

A homemade market fear & greed index (0 = extreme fear, 100 = extreme greed)
with daily alerts and a backtest. Named for Buffett's "be fearful when others
are greedy." It includes the actual **Buffett Indicator** (market cap / GDP)
as one of its inputs.

Alerts only for now. Trading waits on a backtest that holds up (see Results).

## Latest reading

![Today's reading](charts/today.png)

![What's driving it](charts/components.png)

![History](charts/history.png)

Charts are regenerated on every `live.py` run (and by `python3 charts.py`), so
they're as fresh as the last commit. Telegram alerts attach the first two.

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
python3 walkforward.py      # out-of-sample test of the fear/trend split
python3 charts.py           # re-render charts/*.png
```

Cron (weekdays after the close):

```
30 17 * * 1-5 /Users/matteoshafer/buffett-fear-greed/run_daily.sh
```

Alerts fire on a zone change or a move of ≥10 points in a day, at most once per date.
Set `ALERT_ALWAYS_SEND_DAILY = True` to get a summary every day.

## Results (2003-08 → 2026-12, 5,862 days)

![Forward returns by zone](charts/zones.png)

![Backtest](charts/backtest.png)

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

Averaging them together cancels the signal.

## Split gauges + walk-forward test (`python3 walkforward.py`)

So the index now also reports two separate gauges (alerts show both):

- **Fear gauge** = mean of `vol_term`, `volatility`, `safe_haven`, `buffett` (contrarian)
- **Trend gauge** = mean of `credit`, `breadth` (trend-confirming)

That grouping was picked by looking at the full 2003–2026 sample, so
`walkforward.py` re-derives it every January from past data only. Each
component's sign and weight come from its correlation with 63-day forward
returns, using only returns that had fully played out by the refit date.

Out-of-sample, 2007-01 → 2026-12:

| | 1m | 3m | 6m | 12m |
|---|---|---|---|---|
| Walk-forward edge (want +) | −0.02 | −0.04 | −0.02 | −0.06 |
| Fear gauge, fixed (want −) | −0.11 | −0.10 | −0.10 | −0.06 |
| Trend gauge, fixed (want +) | +0.08 | +0.22 | +0.23 | +0.13 |

| Strategy | CAGR | Sharpe | MaxDD | Exposure | Trades |
|---|---|---|---|---|---|
| Buy & hold SPY | 10.4% | 0.60 | −55% | 100% | 0 |
| Walk-forward (long if edge > 0) | 1.7% | 0.19 | −41% | 31% | 373 |
| Fixed split, out when fear > 75 & trend < 50 **[in-sample]** | 11.1% | 0.64 | −49% | 87% | 345 |

**Takeaways:**

- **The honest test fails.** The walk-forward model loses badly. Its early refits
  (2007–2009) had only ~3 years of history to learn from, got the signs backwards
  going into 2008 and spent most of the recovery in cash.
- **The fixed split only edges out buy & hold, and only in-sample.** It trades
  ~17×/year, so before costs and taxes the edge is about zero.
- **The trend gauge is the most promising piece.** From 2010 on, every walk-forward
  refit independently found `credit` and `breadth` positive, so that part is
  plausibly real rather than hindsight.
- **Not ready for trading.** Candidates to test next: trend gauge alone as a risk
  filter, a less twitchy exit (fewer trades), and adding T-bill returns for cash.
