"""Daily live runner: recompute the index, save the history, send alerts.

Usage:
    python3 live.py            # normal cron run (alerts only on events)
    python3 live.py --send     # force-send today's summary (e.g. to test Telegram)
"""
from __future__ import annotations

import argparse
import os

import pandas as pd

import alerts
import config
import data_sources
import index


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--send", action="store_true", help="force-send today's summary")
    p.add_argument("--no-cache", action="store_true")
    args = p.parse_args()

    closes, fred = data_sources.load_all(use_cache=not args.no_cache)
    history = index.compute(closes, fred)

    os.makedirs(os.path.dirname(config.HISTORY_PATH), exist_ok=True)
    history.round(2).to_csv(config.HISTORY_PATH)
    print(f"[live] {len(history)} days -> {config.HISTORY_PATH} "
          f"({history.index[0].date()} to {history.index[-1].date()})")

    alerts.run(history, data_sources.crypto_fear_greed(), force=args.send)


if __name__ == "__main__":
    pd.set_option("mode.chained_assignment", None)
    main()
