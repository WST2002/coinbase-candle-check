# coinbase-candle-check

**Does an exchange's official 1-minute candle contain every trade of that minute?** I rebuilt Coinbase's candles from every single trade and compared them.

![One minute of BTC/USD: every trade against Coinbase's official high and low](results/zoom-2031.png)

## The problem

Charts, trading bots and backtests all run on 1-minute candles. If a candle's high or low leaves a trade out, every tool built on that candle misses that price too.

At 20:31 UTC on 7 December 2026, my own candle for BTC/USD said the high was **$47,630.33**. Coinbase's official candle for the same minute said **$47,624.91**. The trade at $47,630.33 is real: it is in Coinbase's own public trade history (trade ID 1174703643). In that one minute, 39 trades went above the official high.

## What this repo does

1. Streams every Coinbase trade (public websocket, no API key) into a [Tiger Cloud](https://www.tigerdata.com/) hypertable.
2. Backfills a longer window from Coinbase's public REST trade history into a second hypertable.
3. Rebuilds 1-minute candles from the trades and compares them with Coinbase's official candles.
4. Counts a minute only when it passes three checks: it is settled, the summed volume equals the official candle's volume to 8 decimal places, and the trade IDs are consecutive with none missing.

## Result

Three hours (06:15 to 09:15 UTC, 8 December 2026), three markets, 536 complete minutes:

| | BTC/USD | ETH/USD | SOL/USD |
|---|---|---|---|
| Complete minutes | 178 | 179 | 179 |
| Minutes where real trades went past the official high or low | 78 | 35 | 9 |

In **122 of 536 minutes**, real trades went past the official high or low, while the volume matched exactly. The per-minute data is in [`results/study.csv`](results/study.csv).

![Share of complete minutes with trades outside the official candle](results/study.png)

The full write-up, with the method and the open questions: [dev.to/wst2002rk](https://dev.to/wst2002rk)

## Check one minute yourself (no database needed)

```bash
python check_candle.py
```

It uses only the Python standard library. It takes a recent settled BTC/USD minute, downloads every trade of that minute from Coinbase's public API, and prints the official high and low next to the high and low of the trades.

## Run the whole pipeline

You need Python 3.10+, a Tiger Cloud service and the [Tiger CLI](https://docs.tigerdata.com/) logged in. The scripts ask the CLI for the connection string, so no password is stored in any file.

```bash
pip install -r requirements.txt
tiger db query <service-id> --command "$(cat sql/schema.sql)"

python ingest.py <service-id> 600           # ticker feed -> crypto_ticks
python ingest_trades.py <service-id> 600    # every trade -> crypto_trades
python backfill.py <service-id> "2026-12-08 06:15" "2026-12-08 09:15" BTC-USD   # trade history -> crypto_trades_rest

python study.py <service-id> "2026-12-08 06:15" "2026-12-08 09:15"     # writes study.csv and study.png
python compare.py <service-id> "2026-12-07 20:26" "2026-12-07 20:44"   # writes compare.csv and candles.png
python zoom.py <service-id> "2026-12-07 20:31" zoom.png                # one minute, every trade
```

`study.py` and `facts.py` read `crypto_trades` by default. Set `TRADES_TABLE=crypto_trades_rest` to read the backfilled table. If the `tiger` binary is not on your PATH, set `TIGER` to its location.

| File | What it does |
|---|---|
| `ingest.py` | Coinbase ticker channel into `crypto_ticks`, in batches |
| `ingest_trades.py` | Coinbase matches channel (every trade) into `crypto_trades` |
| `backfill.py` | Public REST trade history into `crypto_trades_rest` |
| `study.py` | Candles from trades against official candles for BTC, ETH and SOL |
| `compare.py` | Ticker candles, trade candles and official candles side by side |
| `zoom.py` | Chart of every trade in one minute with the official high and low |
| `facts.py`, `outliers.py`, `stats.py` | Extra figures: where in the minute the trades fall, their size and side |
| `sql/` | Table definitions, the continuous aggregate and the candle query |

Built during MLH Global Hack Week: Open Source Week (December 2026).

## License

MIT

---

Made by **Wageesha Tripathi** · [LinkedIn](https://www.linkedin.com/in/wst2002/) · [Email](mailto:tripathiwageesha2002@gmail.com) · [GitHub](https://github.com/WST2002)
