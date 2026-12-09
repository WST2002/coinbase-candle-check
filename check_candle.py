import json, time, urllib.request
from datetime import datetime, timedelta

BASE = "https://api.exchange.coinbase.com/products/BTC-USD"

def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "candle-check"})
    return json.load(urllib.request.urlopen(req))

def minute_of(t):
    return datetime.fromisoformat(t["time"].replace("Z", "+00:00")).replace(second=0, microsecond=0)

trades = get(f"{BASE}/trades?limit=1000")      # newest first
minute = minute_of(trades[0]) - timedelta(minutes=10)  # candles settle a few minutes late
while minute_of(trades[-1]) >= minute:          # page back until we pass its start
    trades += get(f"{BASE}/trades?limit=1000&after={trades[-1]['trade_id']}")
    time.sleep(0.2)

in_minute = [t for t in trades if minute_of(t) == minute]
prices = [float(t["price"]) for t in in_minute]
volume = sum(float(t["size"]) for t in in_minute)
start = minute.strftime("%Y-%m-%dT%H:%M:%SZ")
low, high, _open, _close, cb_volume = get(f"{BASE}/candles?granularity=60&start={start}&end={start}")[0][1:]

print(f"{start}: {len(in_minute)} trades")
print(f"volume  trades {volume:.8f}  candle {cb_volume:.8f}")
print(f"high    trades {max(prices)}  candle {high}")
print(f"low     trades {min(prices)}  candle {low}")
