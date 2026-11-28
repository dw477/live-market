# Assignment 4.2 — Live Market Workstation

## Completed

The local BTC-USD dashboard plots SMA(3) and SMA(8) over one-minute candles and marks both crossover directions. Replay applies the crossover strategy to a simulated $10,000 account and shows orders, fills, cash, position, equity, and realized and unrealized P&L. The historical backtest uses the same strategy over the full saved SQLite history and displays the candle range, trades, and ending performance.

## Design decisions

Both averages first appear after eight completed closes. The open candle is labeled and excluded from the calculation. Replay and backtest keep the first completed observation as candle time advances. The chart can display later revisions. A regression test showed that using the latest revision would remove the upward crossover that had already triggered a buy. Processing committed observations in receipt order preserved the original decision and its fill, linked to observation IDs #11 and #12 in the test.

The strategy buys 0.01 BTC on an upward cross when flat and sells that lot on a downward cross when long. The order uses the next eligible observed close, where the candle interval starts at or after the decision was received. Simulated execution assumes zero fees and slippage, and an open lot is marked to the latest accepted close.

## Verification

- Spreadsheet formulas provided an independent reference for 17 pairs of moving averages and crossovers at candles 11 and 18. Both batch and incremental results matched. The worked accounting test verified $9,400 cash after a buy, $10 unrealized P&L at the next mark, and $20 realized P&L after the sell.
- The Chromium test exercised the real local app with Yahoo paused. Both SMA lines rendered. Replay showed both crossover directions, pending and filled orders, and the changing position. The synthetic 24-candle backtest filled a buy at $61,800 and a sell at $61,300. It ended flat at $9,995 equity and a −0.05% return.
- A separate read-only backtest on the locally saved Yahoo sample accepted 157 completed candles, recorded 11 fills, and ended at $9,995.40 equity with 0.01 BTC open. That confirms the strategy can process the existing observation database.
- A clean checkout passed all 10 unit tests and the Chromium browser test. The GitHub Actions workflow runs both suites on pushes and pull requests.

## Limitations

The results cover BTC-USD with two fixed windows and short samples. The fill price is an observed close used as an execution proxy. Real fees, slippage, and liquidity could change the result. Yahoo can deliver delayed or revised prices, and saved observations may omit part of a candle. The samples demonstrate the strategy and accounting flow. Future performance remains uncertain.

## Repository and evidence

- [Repository](https://github.com/dw477/live-market)
- [Commit `214cd8e`](https://github.com/dw477/live-market/commit/214cd8e033aa44fdc201c2a47edaa22edd39fe6d)
- [Readme File](https://github.com/dw477/live-market/blob/214cd8e033aa44fdc201c2a47edaa22edd39fe6d/docs/README.md)
- [Design](https://github.com/dw477/live-market/blob/214cd8e033aa44fdc201c2a47edaa22edd39fe6d/docs/design.md)
- [Evidence](https://github.com/dw477/live-market/blob/214cd8e033aa44fdc201c2a47edaa22edd39fe6d/docs/evidence.md)
- [AI Disclosure](https://github.com/dw477/live-market/blob/214cd8e033aa44fdc201c2a47edaa22edd39fe6d/docs/AI-USE.md)
- [Demonstration video](https://github.com/dw477/live-market/blob/main/docs/reports/report%202/recording.mp4)
