"""Backfill every trade from Coinbase's public REST trades endpoint into the
hypertable crypto_trades_rest, paging back with the `after` cursor.

Usage: python backfill.py <service-id> <from> <to> [product] [resume-after-trade-id]
"""
import json
import os
import subprocess
import sys
import time
import urllib.request
from datetime import datetime, timezone

import psycopg2
import psycopg2.extras

PRODUCTS = {"BTC-USD": "BTC/USD", "ETH-USD": "ETH/USD", "SOL-USD": "SOL/USD"}
INSERT = "INSERT INTO crypto_trades_rest (time, symbol, price, size, trade_id) VALUES %s"


def db_uri(service_id):
    out = subprocess.run(
        [os.environ.get("TIGER", "tiger"), "db", "uri", service_id, "--with-password"],
        capture_output=True, text=True, check=True,
    )
    return out.stdout.strip()


def get(url):
    for attempt in range(5):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "candle-check"})
            return json.load(urllib.request.urlopen(req, timeout=30))
        except Exception as err:  # rate limit or network blip: wait and retry
            print("retry", attempt, err, flush=True)
            time.sleep(2 + 2 * attempt)
    raise RuntimeError(f"failed: {url}")


def parse(t):
    return datetime.fromisoformat(t.replace("Z", "+00:00"))


def main():
    start = datetime.fromisoformat(sys.argv[2]).replace(tzinfo=timezone.utc)
    end = datetime.fromisoformat(sys.argv[3]).replace(tzinfo=timezone.utc)
    conn = psycopg2.connect(db_uri(sys.argv[1]))
    with conn, conn.cursor() as cur:
        cur.execute("""CREATE TABLE IF NOT EXISTS crypto_trades_rest (
            "time" TIMESTAMPTZ, symbol TEXT, price DOUBLE PRECISION,
            size DOUBLE PRECISION, trade_id BIGINT
        ) WITH (tsdb.hypertable, tsdb.segmentby='symbol', tsdb.orderby='time DESC')""")
    only = sys.argv[4] if len(sys.argv) > 4 else None
    for product, symbol in PRODUCTS.items():
        if only and product != only:
            continue
        base = f"https://api.exchange.coinbase.com/products/{product}/trades?limit=1000"
        resume = sys.argv[5] if len(sys.argv) > 5 else None
        page, total = get(f"{base}&after={resume}" if resume else base), 0
        while True:
            rows = [(parse(t["time"]), symbol, float(t["price"]), float(t["size"]), t["trade_id"])
                    for t in page if start <= parse(t["time"]) < end]
            if rows:
                with conn, conn.cursor() as cur:
                    psycopg2.extras.execute_values(cur, INSERT, rows)
                total += len(rows)
            if not page or parse(page[-1]["time"]) < start:
                break
            page = get(f"{base}&after={page[-1]['trade_id']}")
            time.sleep(0.12)
        print(f"{symbol}: {total} trades", flush=True)
    conn.close()


if __name__ == "__main__":
    main()
