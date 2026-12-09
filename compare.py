"""Compare 1-minute BTC/USD candles built in Tiger Cloud from two feeds
(ticker -> crypto_ticks, every trade -> crypto_trades) with Coinbase's own candles.

Usage: python compare.py <service-id> <from 'YYYY-MM-DD HH:MM'> <to 'YYYY-MM-DD HH:MM'>
Writes compare.csv and candles.png next to this file.
"""
import csv
import json
import os
import subprocess
import sys
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

import matplotlib
import psycopg2

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Patch  # noqa: E402

HERE = Path(__file__).parent
SQL = """
SELECT time_bucket('1 minute', time) AS m,
       first(price, time), max(price), min(price), last(price, time)
FROM {table}
WHERE symbol = 'BTC/USD' AND time >= %s AND time < %s
GROUP BY m ORDER BY m
"""


def db_uri(service_id):
    out = subprocess.run(
        [os.environ.get("TIGER", "tiger"), "db", "uri", service_id, "--with-password"],
        capture_output=True, text=True, check=True,
    )
    return out.stdout.strip()


def official(start, end):
    url = (
        "https://api.exchange.coinbase.com/products/BTC-USD/candles?granularity=60"
        f"&start={start:%Y-%m-%dT%H:%M:%SZ}&end={end:%Y-%m-%dT%H:%M:%SZ}"
    )
    req = urllib.request.Request(url, headers={"User-Agent": "candle-check"})
    rows = json.load(urllib.request.urlopen(req))
    # Coinbase order: [time, low, high, open, close, volume]
    return {
        datetime.fromtimestamp(r[0], timezone.utc): (r[3], r[2], r[1], r[4]) for r in rows
    }


def main():
    conn = psycopg2.connect(db_uri(sys.argv[1]))
    with conn.cursor() as cur:
        cur.execute("SELECT min(time), max(time) FROM crypto_trades WHERE symbol='BTC/USD' "
                    "AND time >= %s AND time < %s", (sys.argv[2], sys.argv[3]))
        lo, hi = cur.fetchone()
        start = lo.replace(second=0, microsecond=0)
        start = start + timedelta(minutes=1) if lo.second or lo.microsecond else start
        end = hi.replace(second=0, microsecond=0)  # last full minute excluded
        feeds = {}
        for table in ("crypto_ticks", "crypto_trades"):
            cur.execute(SQL.format(table=table), (start, end))
            feeds[table] = {r[0]: r[1:] for r in cur.fetchall()}
    ref = official(start, end)

    minutes = sorted(m for m in ref if start <= m < end)
    stats = {t: {"exact": 0, "max_diff": 0.0} for t in feeds}
    with open(HERE / "compare.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["minute_utc", "feed", "open", "high", "low", "close", "official_ohlc", "max_abs_diff"])
        for m in minutes:
            for t, data in feeds.items():
                ours = data.get(m)
                if ours is None:
                    diff = None
                else:
                    diff = max(abs(a - b) for a, b in zip(ours, ref[m]))
                    stats[t]["max_diff"] = max(stats[t]["max_diff"], diff)
                    stats[t]["exact"] += diff < 0.005
                w.writerow([m.isoformat(), t, *(ours or ("",) * 4), ref[m], diff])

    print(f"window {start:%H:%M}-{end:%H:%M} UTC, {len(minutes)} full minutes")
    for t, s in stats.items():
        print(f"{t}: {s['exact']}/{len(minutes)} candles exact, worst diff ${s['max_diff']:.2f}")

    fig, ax = plt.subplots(figsize=(12, 5), dpi=150)
    trades = feeds["crypto_trades"]
    for i, m in enumerate(minutes):
        if m not in trades:
            continue
        o, h, l, c = trades[m]
        color = "#16a34a" if c >= o else "#dc2626"
        ax.vlines(i, l, h, color=color, linewidth=1)
        ax.bar(i, abs(c - o) or 0.5, bottom=min(o, c), color=color, width=0.6)
    xs = range(len(minutes))
    ax.scatter(xs, [ref[m][1] for m in minutes], marker="_", s=420, linewidths=3, color="#1d4ed8",
               zorder=3, label="Coinbase official 1-min high / low")
    ax.scatter(xs, [ref[m][2] for m in minutes], marker="_", s=420, linewidths=3, color="#1d4ed8", zorder=3)
    handles, _ = ax.get_legend_handles_labels()
    handles += [Patch(color="#16a34a", label="my candle, price went up"),
                Patch(color="#dc2626", label="my candle, price went down")]
    ax.legend(handles=handles, loc="upper left")
    ax.set_xticks(range(0, len(minutes), 5))
    ax.set_xticklabels([minutes[i].strftime("%H:%M") for i in range(0, len(minutes), 5)])
    ax.set_title("BTC/USD 1-minute candles from every trade, stored in a Tiger Cloud hypertable")
    ax.set_xlabel("UTC")
    ax.set_ylabel("USD")
    ax.grid(alpha=0.2)
    fig.tight_layout()
    fig.savefig(HERE / "candles.png")


if __name__ == "__main__":
    main()
