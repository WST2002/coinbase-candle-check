"""Extra facts for the post, over settled + complete minutes only.

For trades outside Coinbase's official 1-minute high/low:
- where in the minute they happen (seconds),
- whether they come alone or in a same-timestamp burst,
- whether the gap survives after dropping trades under $1,000.

Usage: python facts.py <service-id> <from 'YYYY-MM-DD HH:MM'> <to 'YYYY-MM-DD HH:MM'>
"""
import json
import os
import subprocess
import sys
import time
import urllib.request
from collections import Counter
from datetime import datetime, timedelta, timezone

import psycopg2

PRODUCTS = {"BTC/USD": "BTC-USD", "ETH/USD": "ETH-USD", "SOL/USD": "SOL-USD"}
SETTLE = timedelta(minutes=10)


def db_uri(service_id):
    out = subprocess.run(
        [os.environ.get("TIGER", "tiger"), "db", "uri", service_id, "--with-password"],
        capture_output=True, text=True, check=True,
    )
    return out.stdout.strip()


def official(product, start, end):
    rows, t = {}, start
    while t < end:
        stop = min(t + timedelta(hours=4), end)
        url = (f"https://api.exchange.coinbase.com/products/{product}/candles?granularity=60"
               f"&start={t:%Y-%m-%dT%H:%M:%SZ}&end={stop:%Y-%m-%dT%H:%M:%SZ}")
        req = urllib.request.Request(url, headers={"User-Agent": "candle-check"})
        for r in json.load(urllib.request.urlopen(req)):
            rows[datetime.fromtimestamp(r[0], timezone.utc)] = r
        t = stop
        time.sleep(0.3)
    return rows


def main():
    start = datetime.fromisoformat(sys.argv[2]).replace(tzinfo=timezone.utc)
    end = min(datetime.fromisoformat(sys.argv[3]).replace(tzinfo=timezone.utc),
              datetime.now(timezone.utc).replace(second=0, microsecond=0) - SETTLE)
    cur = psycopg2.connect(db_uri(sys.argv[1])).cursor()
    for symbol, product in PRODUCTS.items():
        ref = official(product, start, end)
        cur.execute(
            f"SELECT DISTINCT ON (trade_id) trade_id, time, price, size FROM {os.environ.get('TRADES_TABLE', 'crypto_trades')} "
            "WHERE symbol=%s AND time>=%s AND time<%s", (symbol, start, end))
        by_min = {}
        for tid, t, p, s in cur.fetchall():
            by_min.setdefault(t.replace(second=0, microsecond=0), []).append((tid, t, p, s))
        sec_bins, burst, alone = Counter(), 0, 0
        wide, wide_big, complete = 0, 0, 0
        for m, trades in by_min.items():
            r = ref.get(m)
            if r is None:
                continue
            ids = [x[0] for x in trades]
            vol = sum(x[3] for x in trades)
            if abs(vol - r[5]) >= 1e-8 or max(ids) - min(ids) + 1 != len(ids):
                continue
            complete += 1
            low, high = r[1], r[2]
            stamps = Counter(x[1] for x in trades)
            out = [x for x in trades if x[2] > high or x[2] < low]
            if out:
                wide += 1
                big = [x for x in trades if x[2] * x[3] >= 1000]
                if big and (max(x[2] for x in big) > high or min(x[2] for x in big) < low):
                    wide_big += 1
            for _tid, t, _p, _s in out:
                sec_bins[min(int((t - m).total_seconds() // 10) * 10, 50)] += 1
                if stamps[t] > 1:
                    burst += 1
                else:
                    alone += 1
        n_out = sum(sec_bins.values())
        print(f"{symbol}: complete minutes {complete}, minutes with trades outside {wide}, "
              f"still outside using only trades >= $1,000: {wide_big}")
        print(f"   outside trades {n_out}: in a same-timestamp burst {burst}, alone {alone}; "
              f"by second of minute {dict(sorted(sec_bins.items()))}")


if __name__ == "__main__":
    main()
