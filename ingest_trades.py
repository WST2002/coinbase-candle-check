"""Every trade (Coinbase 'matches' channel) -> Tiger Cloud hypertable crypto_trades.

Usage: python ingest_trades.py <service-id> [seconds]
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
INSERT = "INSERT INTO crypto_trades (time, symbol, price, size, trade_id) VALUES %s"


def db_uri(service_id):
    out = subprocess.run(
        [os.environ.get("TIGER", "tiger"), "db", "uri", service_id, "--with-password"],
        capture_output=True, text=True, check=True,
    )
    return out.stdout.strip()


def connect():
    ws = websocket.create_connection(FEED, timeout=30)
    ws.send(json.dumps({"type": "subscribe", "product_ids": list(PRODUCTS), "channels": ["matches"]}))
    return ws


def flush(conn, batch):
    with conn, conn.cursor() as cur:
        psycopg2.extras.execute_values(cur, INSERT, batch)


def main():
    service_id = sys.argv[1]
    run_for = int(sys.argv[2]) if len(sys.argv) > 2 else 300
    conn = psycopg2.connect(db_uri(service_id))
    ws = connect()

    batch, total, end = [], 0, time.time() + run_for
    while time.time() < end:
        try:
            msg = json.loads(ws.recv())
        except (websocket.WebSocketException, OSError) as err:
            print(f"reconnecting after: {err}", flush=True)
            time.sleep(2)
            ws = connect()
            continue
        if msg.get("type") != "match":
            continue
        batch.append((
            datetime.fromisoformat(msg["time"].replace("Z", "+00:00")),
            PRODUCTS[msg["product_id"]],
            float(msg["price"]),
            float(msg["size"]),
            msg["trade_id"],
        ))
        if len(batch) >= BATCH_SIZE:
            flush(conn, batch)
            total += len(batch)
            batch = []
    if batch:
        flush(conn, batch)
        total += len(batch)
    print(f"done, {total} trades ingested", flush=True)
    ws.close()
    conn.close()


if __name__ == "__main__":
    main()
