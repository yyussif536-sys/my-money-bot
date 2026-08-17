"""
Paper portfolio state — persisted as a JSON file so it survives
restarts of the same Cloud Run instance.

NOTE on Cloud Run: the container filesystem is ephemeral. State will
reset when the service redeploys or the instance recycles. For a
paper-trading bot this is acceptable; if durable state is ever
required, move this to Firestore or a Cloud Storage bucket.
"""

import json
import os
import time

STATE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "state.json")

DEFAULT = {
    "started_at": time.time(),
    "cash": 10_000.0,       # paper dollars
    "btc": 0.0,             # paper bitcoin
    "trades": [],           # [{time, side, btc, price, value}]
    "last_trade_at": 0,
}


def load():
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, "r") as f:
                data = json.load(f)
            for key, val in DEFAULT.items():
                data.setdefault(key, val)
            return data
        except (json.JSONDecodeError, OSError):
            pass
    return dict(DEFAULT)


def save(state):
    try:
        with open(STATE_FILE, "w") as f:
            json.dump(state, f, indent=2)
    except OSError:
        pass  # never crash the bot over a save hiccup


def apply_trade(state, side, btc, price, now):
    """Apply a paper trade and log it. Returns the trade dict."""
    value = round(btc * price, 2)
    if side == "BUY":
        state["cash"] = round(state["cash"] - value, 2)
        state["btc"] = round(state["btc"] + btc, 8)
    else:
        state["cash"] = round(state["cash"] + value, 2)
        state["btc"] = round(state["btc"] - btc, 8)

    trade = {
        "time": now,
        "side": side,
        "btc": btc,
        "price": round(price, 2),
        "value": value,
        "cash_after": state["cash"],
        "btc_after": state["btc"],
    }
    state["trades"].insert(0, trade)
    state["trades"] = state["trades"][:50]
    state["last_trade_at"] = now
    save(state)
    return trade
