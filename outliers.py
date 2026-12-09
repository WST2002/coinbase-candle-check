"""List BTC trades outside Coinbase's official 1-min high/low and fetch their side from Coinbase /trades."""
import json, os, subprocess, sys, time, urllib.request
from datetime import datetime, timezone
import psycopg2
uri = subprocess.run([os.environ.get("TIGER", "tiger"), "db", "uri", sys.argv[1], "--with-password"], capture_output=True, text=True).stdout.strip()
start, end = sys.argv[2], sys.argv[3]
def get(u):
    return json.load(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "candle-check"})))
ref = {datetime.fromtimestamp(r[0], timezone.utc): r for r in get(
    f"https://api.exchange.coinbase.com/products/BTC-USD/candles?granularity=60&start={start.replace(' ','T')}Z&end={end.replace(' ','T')}Z")}
c = psycopg2.connect(uri).cursor()
out = []
for m, r in sorted(ref.items()):
    c.execute("select trade_id, time, price, size from crypto_trades where symbol='BTC/USD' and time>=%s and time<%s + interval '1 minute' and (price>%s or price<%s) order by time", (m, m, r[2], r[1]))
    for tid, t, p, s in c.fetchall():
        out.append((m, tid, t, p, s, r[2], r[1]))
print(len(out), "trades outside official range")
for m, tid, t, p, s, hi, lo in out[:40]:
    side = get(f"https://api.exchange.coinbase.com/products/BTC-USD/trades?after={tid+1}&limit=1")[0]
    assert side["trade_id"] == tid
    print(m.strftime("%H:%M"), tid, t.strftime("%S.%f")[:6], p, s, side["side"], "above" if p > hi else "below")
    time.sleep(0.15)
