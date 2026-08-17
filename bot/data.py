"""
Market data layer.

Fetches the Bitcoin price from 11 different public crypto data sources
(no API keys needed). Each source is fetched in its own thread with a
short timeout so one slow/blocked source can't freeze the whole bot.

`fetch_all()` returns:
    {
        "sources":  [ {name, status, price, change, latency_ms, error?}, ... ],
        "alive":    int,
        "total":    int,
        "price":    median consensus price (USD),
        "change":   median 24h change % (over sources that report it),
    }
"""

import concurrent.futures
import statistics
import time

import requests

TIMEOUT = 8  # seconds per source
HEADERS = {"User-Agent": "Mozilla/5.0 (X11; Linux x86_64) MoneyBot/1.0"}


def _p(p):
    """Shorthand for float extraction in one line."""
    return lambda j: float(p(j))


# --------------------------------------------------------------------------
# The 11 sources
# --------------------------------------------------------------------------
SOURCES = [
    {
        "name": "Coinbase",
        "url": "https://api.coinbase.com/v2/prices/BTC-USD/spot",
        "price": _p(lambda j: j["data"]["amount"]),
    },
    {
        "name": "Kraken",
        "url": "https://api.kraken.com/0/public/Ticker?pair=XBTUSD",
        "price": _p(lambda j: j["result"]["XXBTZUSD"]["c"][0]),
    },
    {
        "name": "Binance",
        "url": "https://api.binance.com/api/v3/ticker/24hr?symbol=BTCUSDT",
        "price": _p(lambda j: j["lastPrice"]),
        "change": _p(lambda j: j["priceChangePercent"]),
    },
    {
        "name": "CoinGecko",
        "url": "https://api.coingecko.com/api/v3/simple/price"
                "?ids=bitcoin&vs_currencies=usd&include_24hr_change=true",
        "price": _p(lambda j: j["bitcoin"]["usd"]),
        "change": _p(lambda j: j["bitcoin"]["usd_24h_change"]),
    },
    {
        "name": "OKX",
        "url": "https://www.okx.com/api/v5/market/ticker?instId=BTC-USDT",
        "price": _p(lambda j: j["data"][0]["last"]),
        "change": _p(lambda j: (float(j["data"][0]["last"])
                                / float(j["data"][0]["open24h"]) - 1) * 100),
    },
    {
        "name": "Gemini",
        "url": "https://api.gemini.com/v1/pubticker/btcusd",
        "price": _p(lambda j: j["last"]),
    },
    {
        "name": "Bitstamp",
        "url": "https://www.bitstamp.net/api/v2/ticker/btcusd/",
        "price": _p(lambda j: j["last"]),
        "change": _p(lambda j: (float(j["last"]) / float(j["open"]) - 1) * 100),
    },
    {
        "name": "KuCoin",
        "url": "https://api.kucoin.com/api/v1/market/orderbook/level1"
                "?symbol=BTC-USDT",
        "price": _p(lambda j: j["data"]["price"]),
    },
    {
        "name": "Bybit",
        "url": "https://api.bybit.com/v5/market/tickers"
                "?category=spot&symbol=BTCUSDT",
        "price": _p(lambda j: j["result"]["list"][0]["lastPrice"]),
        "change": _p(lambda j: j["result"]["list"][0]["price24hPcnt"]),
    },
    {
        "name": "MEXC",
        "url": "https://api.mexc.com/api/v3/ticker/24hr?symbol=BTCUSDT",
        "price": _p(lambda j: j["lastPrice"]),
        "change": _p(lambda j: j["priceChangePercent"]),
    },
    {
        "name": "Yahoo Finance",
        "url": "https://query1.finance.yahoo.com/v8/finance/chart/BTC-USD"
                "?range=1d&interval=1d",
        "price": _p(lambda j: j["chart"]["result"][0]["meta"]["regularMarketPrice"]),
    },
]


def fetch_one(source):
    """Fetch a single source. Never raises — returns a result dict."""
    start = time.time()
    result = {
        "name": source["name"],
        "status": "OK",
        "price": None,
        "change": None,
        "latency_ms": 0,
        "error": None,
    }
    try:
        r = requests.get(source["url"], headers=HEADERS, timeout=TIMEOUT)
        r.raise_for_status()
        j = r.json()
        result["price"] = round(source["price"](j), 2)
        if "change" in source:
            result["change"] = round(source["change"](j), 3)
    except Exception as exc:  # network blocked, bad JSON, anything
        result["status"] = "FAIL"
        result["error"] = f"{type(exc).__name__}: {exc}"[:140]
    finally:
        result["latency_ms"] = int((time.time() - start) * 1000)
    return result


def fetch_all():
    """Fetch every source in parallel and build the consensus summary."""
    with concurrent.futures.ThreadPoolExecutor(max_workers=len(SOURCES)) as ex:
        results = list(ex.map(fetch_one, SOURCES))

    alive = sum(1 for r in results if r["status"] == "OK")
    prices = [r["price"] for r in results
              if r["status"] == "OK" and r["price"] is not None]
    changes = [r["change"] for r in results
               if r["status"] == "OK" and r["change"] is not None]

    return {
        "sources": results,
        "alive": alive,
        "total": len(SOURCES),
        "price": round(statistics.median(prices), 2) if prices else None,
        "change": round(statistics.median(changes), 3) if changes else None,
    }
