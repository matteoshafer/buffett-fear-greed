"""Alert rules + delivery. Telegram if TELEGRAM_BOT_TOKEN/TELEGRAM_CHAT_ID are
set in .env (same bot as signal-scanner-bot works fine), otherwise stdout.
alert_state.json remembers the last alerted reading so a cron re-run on the
same day doesn't double-send."""
from __future__ import annotations

import html
import json
import os

import pandas as pd
import requests
from dotenv import load_dotenv

import config

load_dotenv(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env"))

LABELS = {
    "momentum": "Momentum (S&P vs 125d)",
    "volatility": "Volatility (VIX vs 50d)",
    "vol_term": "VIX term structure",
    "credit": "Credit spread",
    "junk_demand": "Junk bond demand",
    "safe_haven": "Stocks vs bonds",
    "breadth": "Breadth (RSP vs SPY)",
    "buffett": "Buffett Indicator (mkt cap/GDP)",
}


def _load_state() -> dict:
    if os.path.exists(config.ALERT_STATE_PATH):
        with open(config.ALERT_STATE_PATH) as f:
            return json.load(f)
    return {}


def _save_state(state: dict) -> None:
    os.makedirs(os.path.dirname(config.ALERT_STATE_PATH), exist_ok=True)
    with open(config.ALERT_STATE_PATH, "w") as f:
        json.dump(state, f, indent=2)


def check_events(history: pd.DataFrame) -> list[str]:
    """Events on the latest row vs the previous one."""
    if len(history) < 2:
        return []
    today, prev = history.iloc[-1], history.iloc[-2]
    events = []
    if config.ALERT_ON_ZONE_CHANGE and today["zone"] != prev["zone"]:
        events.append(f"Zone change: {prev['zone']} → <b>{today['zone']}</b>")
    move = today["composite"] - prev["composite"]
    if abs(move) >= config.ALERT_DAILY_MOVE:
        events.append(f"Big move: {move:+.1f} pts in one day")
    return events


def format_message(history: pd.DataFrame, events: list[str], crypto: dict | None) -> str:
    today = history.iloc[-1]
    date = history.index[-1].date().isoformat()
    lines = [f"<b>Buffett Fear &amp; Greed — {date}</b>",
             f"<b>{today['composite']:.0f}/100 · {html.escape(today['zone'])}</b>"]
    if len(history) >= 6:
        lines.append(f"1d {today['composite'] - history['composite'].iloc[-2]:+.1f} · "
                     f"1w {today['composite'] - history['composite'].iloc[-6]:+.1f}")
    lines.append(f"Fear gauge {today['fear_gauge']:.0f} · Trend gauge {today['trend_gauge']:.0f}")
    if events:
        lines += [""] + [f"⚠️ {e}" for e in events]
    lines.append("")
    for col, label in LABELS.items():
        v = today.get(col)
        lines.append(f"{label}: {'n/a' if pd.isna(v) else f'{v:.0f}'}")
    lines.append(f"Buffett ratio: {today['buffett_ratio']:.0%} of GDP")
    if crypto:
        lines.append(f"\nCrypto F&amp;G (alternative.me): {crypto['value']} · {html.escape(crypto['label'])}")
    return "\n".join(lines)


def send(text: str, photos: list[str] | None = None) -> None:
    token = os.getenv("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.getenv("TELEGRAM_CHAT_ID", "").strip()
    print(text.replace("<b>", "").replace("</b>", "").replace("&amp;", "&"))
    if not (token and chat_id):
        print("[alerts] Telegram not configured; printed only.")
        return
    try:
        r = requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                          data={"chat_id": chat_id, "text": text, "parse_mode": "HTML"},
                          timeout=15)
        r.raise_for_status()
        for p in photos or []:
            if os.path.exists(p):
                with open(p, "rb") as f:
                    requests.post(f"https://api.telegram.org/bot{token}/sendPhoto",
                                  data={"chat_id": chat_id}, files={"photo": f},
                                  timeout=30).raise_for_status()
        print(f"[alerts] sent to Telegram ({len(photos or [])} charts).")
    except Exception as e:
        print(f"[alerts] Telegram send failed: {e}")


def run(history: pd.DataFrame, crypto: dict | None, force: bool = False,
        photos: list[str] | None = None) -> None:
    events = check_events(history)
    date = history.index[-1].date().isoformat()
    state = _load_state()
    already = state.get("last_alert_date") == date

    if (events or config.ALERT_ALWAYS_SEND_DAILY or force) and (not already or force):
        send(format_message(history, events, crypto), photos)
        state.update(last_alert_date=date, last_composite=round(float(history["composite"].iloc[-1]), 1),
                     last_zone=history["zone"].iloc[-1])
        _save_state(state)
    else:
        why = "already alerted for this date" if already else "no events"
        print(f"[alerts] {date}: composite {history['composite'].iloc[-1]:.1f} "
              f"({history['zone'].iloc[-1]}) — {why}, nothing sent.")
