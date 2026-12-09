"""Per-minute BTC/USD stats from crypto_trades vs Coinbase candles: volume, open/close, high/low."""
import json, os, subprocess, sys, urllib.request
from datetime import datetime, timezone
import psycopg2
uri = subprocess.run([os.environ.get("TIGER", "tiger"), "db", "uri", sys.argv[1], "--with-password"], capture_output=True, text=True).stdout.strip()
c = psycopg2.connect(uri).cursor()
c.execute("select time_bucket('1 minute',time),sum(size),max(price),min(price),first(price,time),last(price,time),count(*) from crypto_trades where symbol='BTC/USD' and time>=%s and time<%s group by 1 order by 1", (sys.argv[2], sys.argv[3]))
ours = {r[0]: r[1:] for r in c.fetchall()}
u = f"https://api.exchange.coinbase.com/products/BTC-USD/candles?granularity=60&start={sys.argv[2].replace(' ','T')}Z&end={sys.argv[3].replace(' ','T')}Z"
ref = {datetime.fromtimestamp(r[0], timezone.utc): r for r in json.load(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "candle-check"})))}
vol = oc = n = trades = 0; hd = []; ld = []
for m, (v, h, l, o, cl, cnt) in ours.items():
    r = ref.get(m)
    if not r: continue
    n += 1; trades += cnt
    vol += abs(v - r[5]) < 1e-8; oc += abs(o - r[3]) < .005 and abs(cl - r[4]) < .005
    hd.append(round(h - r[2], 2)); ld.append(round(r[1] - l, 2))
print("minutes", n, "trades", trades, "volume exact", vol, "open+close exact", oc)
print("high above official", sum(x > 0 for x in hd), "max", max(hd), "| low below official", sum(x > 0 for x in ld), "max", max(ld))
print("high BELOW official", sum(x < 0 for x in hd), "| low ABOVE official", sum(x < 0 for x in ld))
