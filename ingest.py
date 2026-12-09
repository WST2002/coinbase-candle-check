"""Real-time crypto ticks -> Tiger Cloud hypertable crypto_ticks.

Source: Coinbase Exchange public websocket (ticker channel, no API key).
Batches rows in memory and inserts each batch in one transaction.
Usage: python ingest.py <service-id> [seconds]
"""
import json
import os
import subprocess
import sys
import time
from datetime import datetime

import psycopg2
import psycopg2.extras
import websocket

PRODUCTS = {"BTC-USD": "BTC/USD", "ETH-USD": "ETH/USD", "SOL-USD": "SOL/USD"}
BATCH_SIZE = 50
FEED = "wss://ws-feed.exchange.coinbase.com"
INSERT = "INSERT INTO crypto_ticks (time, symbol, price, day_volume) VALUES %s"


def db_uri(service_id):
    out = subprocess.run(
        [os.environ.get("TIGER", "tiger"), "db", "uri", service_id, "--with-password"],
        capture_output=True, text=True, check=True,
    )
    return out.stdout.strip()


def main():
    service_id = sys.argv[1]
    run_for = int(sys.argv[2]) if len(sys.argv) > 2 else 300
    conn = psycopg2.connect(db_uri(service_id))
    ws = websocket.create_connection(FEED, timeout=30)
    ws.send(json.dumps({"type": "subscribe", "product_ids": list(PRODUCTS), "channels": ["ticker"]}))

    batch, total, end = [], 0, time.time() + run_for
    while time.time() < end:
        msg = json.loads(ws.recv())
        if msg.get("type") != "ticker":
            continue
        batch.append((
            datetime.fromisoformat(msg["time"].replace("Z", "+00:00")),
            PRODUCTS[msg["product_id"]],
            float(msg["price"]),
            msg["volume_24h"],
        ))
        if len(batch) >= BATCH_SIZE:
            with conn, conn.cursor() as cur:
                psycopg2.extras.execute_values(cur, INSERT, batch)
            total += len(batch)
            print(f"{datetime.now():%H:%M:%S} inserted batch of {len(batch)}, total {total}", flush=True)
            batch = []

    if batch:
        with conn, conn.cursor() as cur:
            psycopg2.extras.execute_values(cur, INSERT, batch)
        total += len(batch)
    print(f"done, {total} rows ingested", flush=True)
    ws.close()
    conn.close()


if __name__ == "__main__":
    main()
