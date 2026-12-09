-- 1-minute candles rebuilt from every trade, with a completeness check.
SELECT time_bucket('1 minute', time) AS minute,
       sum(size)                                   AS volume,
       max(price)                                  AS high,
       min(price)                                  AS low,
       (array_agg(price ORDER BY trade_id))[1]      AS open,
       (array_agg(price ORDER BY trade_id DESC))[1] AS close,
       count(*)                                    AS trades,
       max(trade_id) - min(trade_id) + 1           AS id_span  -- equals trades when no ID is missing
FROM (SELECT DISTINCT ON (trade_id) * FROM crypto_trades WHERE symbol = 'BTC/USD') t
GROUP BY minute ORDER BY minute;

-- No trade is stored twice when both numbers are equal.
SELECT count(*) AS all_rows, count(DISTINCT (symbol, trade_id)) AS distinct_trades FROM crypto_trades;
SELECT count(*) AS all_rows, count(DISTINCT (symbol, trade_id)) AS distinct_trades FROM crypto_trades_rest;
