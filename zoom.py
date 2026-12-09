"""Zoomed chart of one minute: every BTC/USD trade from crypto_trades, with
Coinbase's official 1-minute high and low drawn as lines.

Usage: python zoom.py <service-id> <minute 'YYYY-MM-DD HH:MM'> <out.png>
"""
import json
import os
import subprocess
import sys
import urllib.request
from datetime import datetime, timezone

import matplotlib
import psycopg2

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402


def db_uri(service_id):
    out = subprocess.run(
        [os.environ.get("TIGER", "tiger"), "db", "uri", service_id, "--with-password"],
        capture_output=True, text=True, check=True,
    )
    return out.stdout.strip()


def main():
    service_id, minute, out = sys.argv[1], sys.argv[2], sys.argv[3]
    m = datetime.fromisoformat(minute).replace(tzinfo=timezone.utc)
    url = ("https://api.exchange.coinbase.com/products/BTC-USD/candles?granularity=60"
           f"&start={m:%Y-%m-%dT%H:%M:%SZ}&end={m:%Y-%m-%dT%H:%M:%SZ}")
    req = urllib.request.Request(url, headers={"User-Agent": "candle-check"})
    _t, low, high, _o, _c, _v = json.load(urllib.request.urlopen(req))[0]

    cur = psycopg2.connect(db_uri(service_id)).cursor()
    cur.execute("SELECT time, price FROM crypto_trades WHERE symbol='BTC/USD' "
                "AND time >= %s AND time < %s + interval '1 minute' ORDER BY time, trade_id", (m, m))
    rows = cur.fetchall()
    secs = [(t - m).total_seconds() for t, _ in rows]
    prices = [p for _, p in rows]
    outside = [(s, p) for s, p in zip(secs, prices) if p > high or p < low]

    fig, ax = plt.subplots(figsize=(12, 5), dpi=150)
    ax.scatter(secs, prices, s=6, color="#94a3b8", label=f"every trade in the minute ({len(rows)})")
    ax.scatter([s for s, _ in outside], [p for _, p in outside], s=28, color="#b91c1c", marker="D",
               label=f"trades outside Coinbase's candle ({len(outside)})")
    ax.axhline(high, color="#1d4ed8", linewidth=2, linestyle="--", label=f"Coinbase candle high ${high:,.2f}")
    ax.axhline(low, color="#1d4ed8", linewidth=2, linestyle=":", label=f"Coinbase candle low ${low:,.2f}")
    top = max(prices)
    ax.annotate(f"${top:,.2f}", (secs[prices.index(top)], top), textcoords="offset points",
                xytext=(12, -4), fontsize=12, color="#b91c1c", fontweight="bold")
    ax.set_title(f"BTC/USD, {m:%H:%M} UTC on {m:%d %b %Y}: every trade vs the official 1-minute candle")
    ax.set_xlabel("seconds into the minute")
    ax.set_ylabel("USD")
    ax.grid(alpha=0.2)
    ax.legend(loc="lower left", fontsize=10)
    fig.tight_layout()
    fig.savefig(out)
    print(len(rows), "trades,", len(outside), "outside; high", high, "max", top)


if __name__ == "__main__":
    main()
