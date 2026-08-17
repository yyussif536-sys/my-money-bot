"""
💰 My Trading Bot — main app.

A Flask web app that watches Bitcoin across 11 data sources, works out
its "mood", and paper-trades a fake $10,000. Designed to run on Google
Cloud Run, where CPU is only available while a request is being handled.

Instead of a background thread, the robot performs one "cycle" (fetch
prices -> compute mood -> maybe trade) whenever the /tick endpoint is
hit. A Cloud Scheduler job pings /tick every 1 minute, which is
functionally identical to the original 60-second background loop.

Endpoints:
    /            money dashboard (HTML)
    /ping        "pong" — for UptimeRobot keep-alive
    /tick        run one robot cycle (called by Cloud Scheduler)
    /api/diag    JSON: source health + mood + portfolio + trade log
"""

import os
import threading
import time

from flask import Flask, abort, jsonify, render_template, request

from bot import brain, data, state

app = Flask(__name__)

# --------------------------------------------------------------------------
# Global snapshot (updated by run_cycle, called from /tick)
# --------------------------------------------------------------------------
LOCK = threading.Lock()
SNAPSHOT = {
    "data": {"sources": [], "alive": 0, "total": len(data.SOURCES),
             "price": None, "change": None},
    "mood": brain.compute_mood({"alive": 0, "total": len(data.SOURCES),
                                "change": None}),
    "state": state.load(),
    "updated_at": time.time(),
}

# If set, /tick requires this token as ?token=... so random internet
# visitors can't trigger robot cycles.
TICK_TOKEN = os.environ.get("TICK_TOKEN", "")


def run_cycle():
    """One full robot cycle: see the market -> feel -> (maybe) trade."""
    fresh = data.fetch_all()
    mood = brain.compute_mood(fresh)
    paper = state.load()
    now = time.time()

    trade = brain.decide_trade(mood, paper, fresh.get("price"), now)
    if trade:
        side, btc = trade
        state.apply_trade(paper, side, btc, fresh["price"], now)

    with LOCK:
        SNAPSHOT["data"] = fresh
        SNAPSHOT["mood"] = mood
        SNAPSHOT["state"] = paper
        SNAPSHOT["updated_at"] = now

    return {"fresh": fresh, "mood": mood, "trade": trade}


def portfolio_snapshot():
    with LOCK:
        d = SNAPSHOT["data"]
        s = SNAPSHOT["state"]
        price = d.get("price")
        btc_value = round(s["btc"] * price, 2) if price else 0.0
        return {
            "cash": s["cash"],
            "btc": s["btc"],
            "btc_value": btc_value,
            "total_value": round(s["cash"] + btc_value, 2),
            "started_at": s["started_at"],
            "trades": s["trades"],
        }


# Run one cycle at startup so the dashboard has data on first visit.
# This executes during container start, while CPU is guaranteed.
try:
    run_cycle()
except Exception:
    pass


# --------------------------------------------------------------------------
# Routes
# --------------------------------------------------------------------------
@app.route("/")
def index():
    with LOCK:
        mood = SNAPSHOT["mood"]
        d = SNAPSHOT["data"]
        updated = SNAPSHOT["updated_at"]
    return render_template("money.html", mood=mood, data=d, updated_at=updated)


@app.route("/ping")
def ping():
    return "pong", 200


@app.route("/tick")
def tick():
    """Run one robot cycle. Protected by TICK_TOKEN if one is configured."""
    if TICK_TOKEN and request.args.get("token") != TICK_TOKEN:
        abort(403)
    result = run_cycle()
    return jsonify({
        "ok": True,
        "mood": result["mood"]["name"],
        "alive": result["fresh"]["alive"],
        "total": result["fresh"]["total"],
        "price": result["fresh"]["price"],
        "trade": result["trade"],
    })


@app.route("/api/diag")
def diag():
    with LOCK:
        mood = SNAPSHOT["mood"]
        d = SNAPSHOT["data"]
        updated = SNAPSHOT["updated_at"]
    return jsonify({
        "ok": True,
        "time": time.time(),
        "updated_at": updated,
        "mood": mood,
        "data": d,
        "portfolio": portfolio_snapshot(),
    })


@app.errorhandler(404)
def not_found(_e):
    return jsonify({"ok": False, "error": "not found"}), 404


if __name__ == "__main__":
    # Local dev only — on Cloud Run, gunicorn serves the app.
    port = int(os.environ.get("PORT", 8080))
    app.run(host="0.0.0.0", port=port, debug=False, threaded=True)
