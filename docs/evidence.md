# Verification evidence

## Revised approach to late candle corrections

**Instruction excerpt** “Evaluate the strategy on historical data using only information available at each decision time.”

**Question and observation** The existing chart snapshot selects the latest revision for each candle. Applying the batch indicators to that view after a late correction removed the upward crossover on the demo’s eleventh bar. The earlier observation had already triggered a buy that filled at $61,800 before the correction arrived.

**Decision** Process committed rows in insertion order for strategy decisions. Retain every observed revision, and leave the order linked to observations #11 and #12 in the regression case. Keep revised candles available for charting. [Strategy code](../strategy.py) · [Late revision regression](../tests/test_strategy.py)

**Remaining uncertainty** The first close received may reflect a delayed or partial provider view. The backtest shows what this workstation could have acted on with its saved input and chosen fill rule.

## Indicator and account checks

**Instruction excerpt** “Compare batch and incremental SMA values and crossover positions against an independently calculated spreadsheet reference.”

**Evidence and decision** Spreadsheet `AVERAGE` and `SIGN` formulas returned 17 paired values beginning at candle 8 and crosses at candles 11 and 18. The batch chart calculation and stepwise strategy both matched. Separate unit tests covered equal averages, unfinished candles, later changes to inputs, receipts delayed past the next candle’s open, cancelled and rejected orders, and a worked $20 realized gain. [Formula workbook](sma-reference.xlsx) · [Strategy tests](../tests/test_strategy.py)

## Browser and historical checks

**Instruction excerpt** “Verify that replay shows the SMA lines and crossover, advances the order and fill history, and displays the expected backtest totals.”

**Browser observation** Chromium started the app with Yahoo paused. Replay rendered both colored lines, reported the open candle and both crossover directions, moved orders from pending to filled, and showed a 0.01 BTC position before returning flat. The seeded backtest reported 24 completed candles, two fills, $9,995 equity, and a −0.05% return. [Browser test](../browser_tests/test_dashboard.py) · [Push workflow](../.github/workflows/checks.yml)

**Saved Yahoo sample** A separate read-only run on the local Part 4.1 verification database accepted 157 candles with starts from 00:24 to 03:00 UTC on November 13, 2026. It recorded 11 fills and ended with 0.01 BTC, $9,995.40 equity, and a −0.046% return. This sample shows the engine operating on existing provider observations. The synthetic seed provides a reproducible dataset up to the exact prices, orders, and account totals.
