# Live Market Workstation

A local BTC-USD dashboard with one-minute Yahoo Finance candles, volume, two simple moving averages, paper trading during replay, and a historical backtest from SQLite.

## Start on Windows

From the project directory with Python 3.10 or newer:

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m uvicorn app:app
```

Open http://127.0.0.1:8000. FastAPI creates `data/market.sqlite3` and initializes its schema on startup. To use a different file, set the `MARKET_DB` environment variable before starting. The application uses public Yahoo Finance endpoints and requires no credentials. Vue and Lightweight Charts are served locally with their licenses.

## Use the dashboard

- **Live** indicates a recent Yahoo quote. **Stale** indicates a quote over 90 seconds old. **Unavailable** indicates a connection failure or a simulated outage. The data age is measured from the provider timestamp.
- The **SQLite observation** number identifies the latest displayed quote's committed row. **Simulate outage** pauses Yahoo ingestion and keeps the existing chart visible. **Resume feed** reconnects to Yahoo.
- **SMA(3)** and **SMA(8)** appear after eight completed candles. The chart marks upward and downward crosses. The open candle is labeled and excluded from the calculation.
- **Replay** plays up to 120 saved observations in receipt order at 10 observations per second. The paper account starts fresh at $10,000 and shows orders, fills, positions, and P&L as the observations play. **Back to feed** restores the current dashboard.
- **Run backtest** evaluates the same strategy from scratch on the full saved history and shows the tested candle range, trade history, and ending account.

## Offline demo on Windows

Run these commands from the repository root after installing the app requirements. The seed creates 96 synthetic observations covering 24 completed candles. If `data/demo.sqlite3` already exists from an earlier run, reuse it and start at the second command.

```powershell
.venv\Scripts\python.exe seed_demo.py
$env:MARKET_DB = 'data/demo.sqlite3'
$env:MARKET_START_PAUSED = '1'
.venv\Scripts\python.exe -m uvicorn app:app
```

At [localhost:8000](http://127.0.0.1:8000), click **Replay** and then **Run backtest**. Both should show a 0.01 BTC buy at $61,800 and a sell at $61,300. The account ends flat with $9,995 equity and a −0.05% return. You can also point `MARKET_DB` at an existing saved Yahoo database. Use a fresh shell for the default live startup.

## Checks

```powershell
.venv\Scripts\python.exe -m unittest discover -s tests -v
.venv\Scripts\python.exe -m pip install -r requirements-test.txt
.venv\Scripts\python.exe -m playwright install chromium
.venv\Scripts\python.exe -m unittest discover -s browser_tests -v
```

GitHub Actions runs both suites on pushes and pull requests. See the [design notes](docs/design.md) and [verification evidence](docs/evidence.md).
