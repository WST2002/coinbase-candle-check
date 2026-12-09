"""Compare 1-minute candles built from every trade (crypto_trades in Tiger Cloud)
with Coinbase's published candles, for BTC, ETH and SOL.

A minute counts only if my summed volume equals Coinbase's candle volume
(to 1e-8), which shows I captured every trade in that minute.

Usage: python study.py <service-id> <start 'YYYY-MM-DD HH:MM'> <end 'YYYY-MM-DD HH:MM'>
Writes study.csv and study.png next to this file.
"""
import csv
import json
import os
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

import matplotlib
import psycopg2

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

HERE = Path(__file__).parent
PRODUCTS = {"BTC/USD": "BTC-USD", "ETH/USD": "ETH-USD", "SOL/USD": "SOL-USD"}
TABLE = os.environ.get("TRADES_TABLE", "crypto_trades")
SETTLE = timedelta(minutes=10)  # Coinbase candles keep changing for a few minutes
SQL = """
WITH t AS (SELECT DISTINCT ON (trade_id) * FROM {table}
           WHERE symbol = %s AND time >= %s AND time < %s)
SELECT time_bucket('1 minute', time) AS m, sum(size), max(price), min(price),
       (array_agg(price ORDER BY trade_id))[1], (array_agg(price ORDER BY trade_id DESC))[1],
       count(*), max(trade_id) - min(trade_id) + 1
FROM t GROUP BY m ORDER BY m
"""
DUPES = """
SELECT symbol, count(*) - count(DISTINCT trade_id) FROM {table}
WHERE time >= %s AND time < %s GROUP BY symbol
"""


def db_uri(service_id):
    out = subprocess.run(
        [os.environ.get("TIGER", "tiger"), "db", "uri", service_id, "--with-password"],
        capture_output=True, text=True, check=True,
    )
    return out.stdout.strip()


def official(product, start, end):
    """Coinbase returns at most 300 candles per call, so page in 5-hour steps."""
    rows, t = {}, start
    while t < end:
        stop = min(t + timedelta(hours=5), end)
        url = (f"https://api.exchange.coinbase.com/products/{product}/candles?granularity=60"
               f"&start={t:%Y-%m-%dT%H:%M:%SZ}&end={stop:%Y-%m-%dT%H:%M:%SZ}")
        req = urllib.request.Request(url, headers={"User-Agent": "candle-check"})
        for r in json.load(urllib.request.urlopen(req)):
            # Coinbase order: [time, low, high, open, close, volume]
            rows[datetime.fromtimestamp(r[0], timezone.utc)] = r
        t = stop
        time.sleep(0.3)
    return rows


def main():
    service_id = sys.argv[1]
    start = datetime.fromisoformat(sys.argv[2]).replace(tzinfo=timezone.utc)
    end = datetime.fromisoformat(sys.argv[3]).replace(tzinfo=timezone.utc)
    end = min(end, datetime.now(timezone.utc).replace(second=0, microsecond=0) - SETTLE)
    cur = psycopg2.connect(db_uri(service_id)).cursor()
    cur.execute(DUPES.format(table=TABLE), (start, end))
    print("duplicate rows per symbol (ignored via DISTINCT ON):", dict(cur.fetchall()))

    summary, chart = {}, {}
    with open(HERE / "study.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["symbol", "minute_utc", "trades", "my_high", "cb_high", "my_low", "cb_low",
                    "volume_match"])
        for symbol, product in PRODUCTS.items():
            cur.execute(SQL.format(table=TABLE), (symbol, start, end))
            mine = {r[0]: r[1:] for r in cur.fetchall()}
            ref = official(product, start, end)
            s = {"minutes": 0, "complete": 0, "id_gaps": 0, "trades": 0, "high_above": 0,
                 "low_below": 0, "either": 0, "high_below": 0, "low_above": 0, "open_diff": 0,
                 "close_diff": 0, "max_gap": 0.0, "max_gap_pct": 0.0, "max_gap_minute": None}
            gaps = []
            for m, (vol, hi, lo, op, cl, n, span) in sorted(mine.items()):
                r = ref.get(m)
                if r is None:
                    continue
                s["minutes"] += 1
                match = abs(float(vol) - r[5]) < 1e-8
                w.writerow([symbol, m.isoformat(), n, hi, r[2], lo, r[1], match])
                if not match:
                    continue
                s["complete"] += 1
                s["id_gaps"] += span != n
                s["open_diff"] += abs(op - r[3]) >= 0.005
                s["close_diff"] += abs(cl - r[4]) >= 0.005
                s["trades"] += n
                up, down = round(hi - r[2], 8), round(r[1] - lo, 8)
                s["high_above"] += up > 0
                s["low_below"] += down > 0
                s["either"] += up > 0 or down > 0
                s["high_below"] += up < 0
                s["low_above"] += down < 0
                gap = max(up, down, 0)
                if gap > s["max_gap"]:
                    s["max_gap"], s["max_gap_pct"], s["max_gap_minute"] = gap, 100 * gap / r[2], m
                gaps.append((m, 100 * max(up, down, 0) / r[2]))
            summary[symbol] = s
            chart[symbol] = gaps

    print(f"window {start:%Y-%m-%d %H:%M} to {end:%H:%M} UTC (minutes ended >= 10 min before this run)")
    for symbol, s in summary.items():
        print(json.dumps({k: (str(v) if isinstance(v, datetime) else v) for k, v in s.items()}))
        print(f"{symbol}: {s['minutes']} minutes, {s['complete']} with exact volume "
              f"({s['trades']} trades). Wider than Coinbase in {s['either']} "
              f"(high above {s['high_above']}, low below {s['low_below']}); "
              f"narrower: high below {s['high_below']}, low above {s['low_above']}. "
              f"Biggest gap {s['max_gap']:.2f} USD ({s['max_gap_pct']:.3f}%)")

    fig, ax = plt.subplots(figsize=(12, 4.5), dpi=150)
    colors = {"BTC/USD": "#f59e0b", "ETH/USD": "#6366f1", "SOL/USD": "#10b981"}
    for symbol, gaps in chart.items():
        ax.scatter([g[0] for g in gaps], [g[1] for g in gaps], s=10, color=colors[symbol],
                   label=symbol, alpha=0.8)
    ax.set_title("How far past Coinbase's official 1-minute high/low the real trades went")
    ax.set_ylabel("% beyond official high/low")
    ax.set_xlabel("UTC (minutes where my volume matched Coinbase's exactly)")
    ax.grid(alpha=0.2)
    ax.legend()
    fig.tight_layout()
    fig.savefig(HERE / "study.png")


if __name__ == "__main__":
    main()
