# Data flow and storage

FastAPI subscribes to Yahoo Finance for BTC-USD quotes using yfinance and refreshes up to 60 one-minute OHLCV bars via the history endpoint. Quote timestamps determine the minute bucket. Quotes update price, while Yahoo's OHLCV history supplies minute volume. Rolling quote volume fields are unsuitable for that histogram. A minute can show a missing volume bar while its history observation is pending. A provider-reported zero is stored as zero.

A single local FastAPI worker writes normalized observations to SQLite and publishes committed rows over `/ws`. Vue renders the latest revisions in Lightweight Charts. The WebSocket sends an initial snapshot, individual observations, and feed status. The local outage control pauses the upstream subscription and history ingestion while the dashboard and database remain available. A real connection failure triggers a retry. Source freshness is measured separately from connection state.

## SQLite schema

The append-only `observations` table assigns each revision an integer `id`. The unique candle revision key is `(symbol, start_ms, revision)`. Rows contain OHLC, nullable volume, a completion flag, and an origin of `quote`, `history`, or `clock`. All time columns are UTC epoch milliseconds. `source_ms` is the Yahoo quote timestamp or the history bar's interval start. Clock revisions preserve the latest underlying source timestamp. `receipt_ms` records when the app receives the observation or emits the completion revision. Quote price and first and last quote timestamps support duplicate detection and source-time ordering. The `authoritative` flag identifies a candle reconciled against a history request started after its minute ended.

- Repeat quotes with the same symbol, timestamp, and price are ignored. Unchanged history snapshots are ignored.
- Changed quotes or history produce a new revision. A late quote can extend the high or low and move the open if it predates the first quote, while a newer close stays intact. Different prices sharing one source timestamp are processed in receipt order. Once completed history is available, it supersedes quote-derived values for that minute. Later history corrections still create revisions.
- At rollover the app writes a completion revision. A completed candle can still be corrected. `GET /api/replay` returns the most recent 120 revisions in insertion order, which preserves processing order even when source timestamps arrive out of order.

Yahoo can delay quotes or revise history. Until reconciliation, a candle built from received quotes may miss prices that occurred before subscription or during an outage. The chart shows 60 minutes at most, and replay is bounded to 120 observations. The database retains earlier observations.

## Indicators and paper trading

Each average uses the most recent 3 or 8 completed closes. Both lines start after eight completed candles. The first nonzero difference establishes the starting side. Equality retains the last nonzero side. A move across that side produces an up or down marker. Unfinished candles can move on the chart while their prices remain outside the indicators.

The feed chart calculates indicators from the latest stored revision of each candle in its visible window. Replay and backtest share the Python strategy in [strategy.py](../strategy.py). They consume committed observations by ascending SQLite ID, the store's insertion order. An observation qualifies once it is complete and its receipt reaches the end of the minute. The strategy accepts each qualifying candle as it advances in candle time. Revisions and older arrivals stay in the observation log. The replay chart can display those corrections while its signals and account keep the closes that were used at decision time.

The account starts with $10,000 and zero BTC. An upward cross submits a 0.01 BTC buy when flat. A downward cross submits a sell of that lot when long. An order fills at the next eligible observed close, where eligibility requires the candle to have started at or after the order's receipt time. At each accepted close the strategy first checks an existing order for a fill, then handles any new signal. An opposite signal cancels an order that is still pending. A buy is rejected if the fill would exceed available cash. Orders and fills include the SQLite IDs of their source observations.

Cash changes by quantity times the simulated fill price. Realized P&L is quantity times sale price minus purchase price, with the price difference calculated before multiplying. Unrealized P&L uses the latest accepted close and the open lot's purchase price. Equity is cash plus the marked position. Return is the change in equity divided by $10,000. A position remains marked at the end of the sample, and a pending order remains visible. Execution assumes zero fees and slippage.

## Strategy endpoints and data limits

- `GET /api/strategy/indicators` returns the completed-close SMA points and crossovers for the current chart snapshot.
- `GET /api/strategy/replay` returns the starting account and up to 120 observation frames. Accepted frames carry the indicator, account summary, and order changes available at that frame.
- `GET /api/strategy/backtest` consumes the full committed history and returns the accepted candle range, ending account, and orders.

The original observation schema, WebSocket messages, and raw replay endpoint are compatible with Part 4.1. Each strategy request calculates a fresh account in memory. `MARKET_START_PAUSED=1` starts with Yahoo ingestion paused and the local database available.

An SMA window counts accepted bars, so gaps can extend its time span. Backfilled bars become available at receipt, so the strategy skips fills at closes that predate its orders even when it receives many bars together. Results describe one instrument and the available sample. The close-price execution proxy omits liquidity, fees, and slippage, and the fixed windows were used for demonstration. The full-history endpoint scans the stored observations on each run.
