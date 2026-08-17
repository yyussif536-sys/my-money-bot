"""
The robot's brain: mood + trading decisions.

Mood depends on two things:
  1. How many data sources the robot can see (alive / total)
  2. The median 24h price change of Bitcoin

Trading is PAPER trading (simulated money) — the robot never touches
real funds. It "buys" when confident, "sells" when scared, and keeps a
public trade log so you can watch it work.
"""

MOODS = [
    # (min_change, emoji, name) — market moods, checked in order
    (2.5, "\U0001f60e", "Greedy"),
    (0.3, "\U0001f642", "Content"),
    (-0.3, "\U0001f610", "Steady"),
    (-2.5, "\U0001f61f", "Nervous"),
    (None, "\U0001f631", "Panic"),
]

BLIND_RATIO = 0.40  # fewer than 40% of sources visible => robot is blind

BUY_MOODS = {"Greedy", "Content"}
SELL_MOODS = {"Panic", "Nervous"}

TRADE_COOLDOWN = 30 * 60  # seconds between trades


def compute_mood(snapshot):
    """Return the robot's current mood dict from a data snapshot."""
    alive = snapshot.get("alive", 0)
    total = max(snapshot.get("total", 1), 1)
    ratio = alive / total
    change = snapshot.get("change")

    reasons = []

    if alive == 0 or ratio < BLIND_RATIO:
        emoji, name = "\U0001f635", "Blind"
        reasons.append(f"can barely see the market ({alive}/{total} sources)")
    elif change is None:
        emoji, name = "\U0001f610", "Steady"
        reasons.append("no 24h change data yet \u2014 holding steady")
    else:
        emoji, name = "\U0001f631", "Panic"  # fallback
        for min_change, e, n in MOODS:
            if min_change is None or change >= min_change:
                emoji, name = e, n
                break
        reasons.append(
            f"Bitcoin moved {'up' if change >= 0 else 'down'} "
            f"{abs(change):.2f}% in 24h"
        )

    reasons.append(f"sees {alive}/{total} data sources")

    if name in BUY_MOODS:
        reasons.append("in a buying mood \U0001f6d2")
    elif name in SELL_MOODS:
        reasons.append("in a selling mood \U0001f9ef")
    else:
        reasons.append("just watching \U0001f440")

    return {
        "emoji": emoji,
        "name": name,
        "reasons": reasons,
        "alive": alive,
        "total": total,
        "ratio": round(ratio, 2),
    }


def decide_trade(mood, state, price, now):
    """Return ('BUY'|'SELL', btc_amount) or None. Paper money only."""
    if price is None:
        return None

    last = state.get("last_trade_at", 0)
    if now - last < TRADE_COOLDOWN:
        return None

    name = mood.get("name")

    if name in BUY_MOODS and state["cash"] >= 100:
        spend = min(state["cash"] * 0.10, 500)  # 10% of cash, max $500
        return ("BUY", round(spend / price, 8))

    if name in SELL_MOODS and state["btc"] >= 0.0001:
        return ("SELL", round(state["btc"] * 0.25, 8))  # sell 25%

    return None
