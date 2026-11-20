import argparse
from contextlib import closing
from pathlib import Path

from market import MINUTE, MarketStore

START_MS = 1_700_000_040_000
CLOSES = (
    61500, 61250, 61000, 60750, 60500, 60250, 60000, 59750,
    60000, 60600, 61200, 61800, 62400, 62300, 62100, 61900,
    61700, 61500, 61300, 61200, 61100, 61000, 60900, 60800,
)


def seed(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.touch(exist_ok=False)
    store = MarketStore(path)
    with closing(store.db):
        open_price = CLOSES[0]
        for index, close_price in enumerate(CLOSES):
            start_ms = START_MS + index * MINUTE
            for offset in (10_000, 20_000, 30_000):
                price = open_price + (close_price - open_price) * offset / MINUTE
                store.quote(start_ms + offset, start_ms + offset, price)
            end_ms = start_ms + MINUTE
            bar = dict(open=open_price, high=max(open_price, close_price) + 60,
                       low=min(open_price, close_price) - 60, close=close_price, volume=2 + index % 5)
            store.history(start_ms, end_ms, bar, end_ms)
            open_price = close_price


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Create a SQLite database of synthetic BTC-USD observations.")
    parser.add_argument("path", type=Path, nargs="?", default=Path("data/demo.sqlite3"))
    args = parser.parse_args()
    try:
        seed(args.path)
    except FileExistsError:
        parser.error(f"{args.path} already exists. Choose a new path to create another demo database.")
    print(f"Created {args.path}")
