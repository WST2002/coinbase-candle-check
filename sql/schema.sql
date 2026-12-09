-- Tiger Cloud (TimescaleDB) objects used by the scripts.

CREATE TABLE crypto_assets (symbol TEXT, name TEXT);

-- Ticker feed (ingest.py)
CREATE TABLE crypto_ticks (
    "time" TIMESTAMPTZ, symbol TEXT, price DOUBLE PRECISION, day_volume NUMERIC
) WITH (tsdb.hypertable, tsdb.segmentby='symbol', tsdb.orderby='time DESC');

-- Every trade from the websocket 'matches' channel (ingest_trades.py)
CREATE TABLE crypto_trades (
    "time" TIMESTAMPTZ, symbol TEXT, price DOUBLE PRECISION,
    size DOUBLE PRECISION, trade_id BIGINT
) WITH (tsdb.hypertable, tsdb.segmentby='symbol', tsdb.orderby='time DESC');

-- Every trade from the REST trade history (backfill.py creates this one itself)
CREATE TABLE IF NOT EXISTS crypto_trades_rest (
    "time" TIMESTAMPTZ, symbol TEXT, price DOUBLE PRECISION,
    size DOUBLE PRECISION, trade_id BIGINT
) WITH (tsdb.hypertable, tsdb.segmentby='symbol', tsdb.orderby='time DESC');

-- 1-minute candles from the ticker feed, refreshed every minute
CREATE MATERIALIZED VIEW one_min_candle
WITH (timescaledb.continuous) AS
SELECT time_bucket('1 minute', "time") AS bucket,
       symbol,
       first(price, "time") AS open,
       max(price) AS high,
       min(price) AS low,
       last(price, "time") AS close,
       last(day_volume, "time") AS day_volume
FROM crypto_ticks
GROUP BY bucket, symbol;

SELECT add_continuous_aggregate_policy('one_min_candle',
  start_offset => INTERVAL '1 hour', end_offset => INTERVAL '1 minute',
  schedule_interval => INTERVAL '1 minute');
