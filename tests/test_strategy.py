import unittest
from contextlib import closing
from decimal import Decimal

from market import MINUTE, MarketStore
from seed_demo import CLOSES, START_MS
from strategy import MovingAverages, PaperStrategy, chart_indicators


def candle(index, close, *, complete=1, receipt_ms=None, observation_id=None):
    start_ms = START_MS + index * MINUTE
    return dict(id=index + 1 if observation_id is None else observation_id, start_ms=start_ms,
                receipt_ms=start_ms + MINUTE if receipt_ms is None else receipt_ms,
                close=close, complete=complete)


def observe_prices(prices):
    strategy = PaperStrategy()
    for index, price in enumerate(prices):
        strategy.observe(candle(index, price))
    return strategy


class StrategyTests(unittest.TestCase):
    def test_batch_and_incremental_against_spreadsheet(self):
        # Calculated independently with AVERAGE and SIGN in docs/sma-reference.xlsx.
        reference = [
            (60000, 60625), (59916.6666666667, 60437.5), (60116.6666666667, 60356.25),
            (60600, 60381.25), (61200, 60512.5), (61800, 60750), (62166.6666666667, 61006.25),
            (62266.6666666667, 61268.75), (62100, 61537.5), (61900, 61750),
            (61700, 61862.5), (61500, 61875), (61333.3333333333, 61800),
            (61200, 61637.5), (61100, 61475), (61000, 61325), (60900, 61187.5),
        ]
        batch = chart_indicators([candle(i, close) for i, close in enumerate(CLOSES)])
        engine = PaperStrategy()
        incremental = []
        for i, close in enumerate(CLOSES):
            self.assertIsNone(engine.observe(candle(i, close * 2, complete=0)))
            frame = engine.observe(candle(i, close))
            if frame["indicator"]:
                incremental.append(frame["indicator"])
        self.assertEqual(incremental, batch)
        self.assertEqual(len(batch), len(reference))
        for i, (point, (short, long)) in enumerate(zip(batch, reference), start=7):
            self.assertEqual(point["start_ms"], START_MS + i * MINUTE)
            self.assertAlmostEqual(point["sma_short"], short)
            self.assertAlmostEqual(point["sma_long"], long)
        self.assertEqual([(i, point["crossover"]) for i, point in enumerate(batch, start=8)
                          if point["crossover"]], [(11, "up"), (18, "down")])

    def test_equality_keeps_the_last_nonzero_side(self):
        averages = MovingAverages()
        points = [averages.add(i, Decimal(price)) for i, price in enumerate(
            [10] * 7 + [7] + [10] * 8 + [13]
        )]
        self.assertTrue(all(point is None for point in points[:7]))
        self.assertTrue(all(point["crossover"] is None for point in points[7:10]))
        self.assertEqual(points[10]["crossover"], "up")
        self.assertEqual(points[15]["sma_short"], points[15]["sma_long"])
        self.assertIsNone(points[16]["crossover"])

    def test_worked_accounting_example(self):
        strategy = observe_prices(CLOSES[:11])
        self.assertEqual(strategy.results()["orders"][0]["status"], "pending")
        buy = strategy.observe(candle(11, 60_000))
        self.assertEqual(buy["orders"][0]["fill_price"], 60_000)
        self.assertEqual(buy["account"]["cash"], 9_400)
        self.assertEqual(buy["account"]["position"], 0.01)
        mark = strategy.observe(candle(12, 61_000))
        self.assertEqual(mark["account"]["unrealized"], 10)
        self.assertEqual(mark["account"]["equity"], 10_010)
        for i, close in enumerate([62400, 62400, 62300, 62100, 61500, 61000], start=13):
            strategy.observe(candle(i, close))
        self.assertEqual(strategy.results()["orders"][-1]["side"], "sell")
        self.assertEqual(strategy.results()["orders"][-1]["status"], "pending")
        sell = strategy.observe(candle(19, 62_000))
        self.assertEqual(sell["orders"][0]["fill_price"], 62_000)
        self.assertEqual(sell["account"], dict(cash=10_020, equity=10_020, position=0,
                                               realized=20, unrealized=0, return_pct=0.2))

    def test_delayed_receipt_cannot_fill_from_an_already_started_candle(self):
        strategy = observe_prices(CLOSES[:10])
        decision = START_MS + 11 * MINUTE + 1
        signal = strategy.observe(candle(10, CLOSES[10], receipt_ms=decision))
        self.assertEqual(signal["orders"][0]["order_ms"], decision)
        self.assertEqual(strategy.observe(candle(11, 63_000))["orders"], [])
        fill = strategy.observe(candle(12, 61_000))["orders"][0]
        self.assertEqual(fill["fill_candle_ms"], START_MS + 12 * MINUTE)
        self.assertEqual(fill["fill_price"], 61_000)

    def test_future_observations_leave_earlier_frames_intact(self):
        def run(prices):
            strategy = PaperStrategy()
            return [strategy.observe(candle(i, price)) for i, price in enumerate(prices)]

        original = run(CLOSES)
        alternative = run(CLOSES[:12] + (50_000,) * 12)
        self.assertEqual(original[:12], alternative[:12])
        self.assertEqual(original[10]["orders"][0]["status"], "pending")
        self.assertEqual(original[11]["orders"][0]["status"], "filled")
        self.assertNotEqual(original[12:], alternative[12:])

    def test_revised_candle_stays_stored_without_rewriting_the_signal(self):
        store = MarketStore(":memory:")
        with closing(store.db):
            for i, close in enumerate(CLOSES[:12]):
                row = candle(i, close)
                store.history(row["start_ms"], row["receipt_ms"], bar(close), row["receipt_ms"])
            late_receipt = START_MS + 20 * MINUTE
            store.history(START_MS + 10 * MINUTE, late_receipt, bar(50_000), late_receipt)
            strategy = PaperStrategy()
            for row in store.observations():
                strategy.observe(row)
            latest = chart_indicators(store.snapshot())
            self.assertIsNone(latest[3]["crossover"])
            self.assertEqual(store.snapshot()[10]["revision"], 2)
            self.assertEqual(len(list(store.observations())), 13)
            order = strategy.results()["orders"][0]
            self.assertEqual((order["signal_observation_id"], order["fill_observation_id"]), (11, 12))
            self.assertEqual(order["fill_price"], 61_800)

    def test_opposite_signal_cancels_unfillable_order(self):
        strategy = observe_prices(CLOSES[:10])
        bulk_receipt = START_MS + 30 * MINUTE
        for i, close in enumerate(CLOSES[10:], start=10):
            strategy.observe(candle(i, close, receipt_ms=bulk_receipt))
        orders = strategy.results()["orders"]
        self.assertEqual(len(orders), 1)
        self.assertEqual(orders[0]["status"], "cancelled")
        self.assertEqual(strategy.account()["cash"], 10_000)

    def test_insufficient_cash_rejects_order(self):
        strategy = observe_prices(CLOSES[:11])
        rejected = strategy.observe(candle(11, 1_000_001))["orders"][0]
        self.assertEqual(rejected["status"], "rejected")
        self.assertEqual(strategy.account()["position"], 0)
        self.assertEqual(strategy.account()["cash"], 10_000)


def bar(close):
    return dict(open=close, high=close, low=close, close=close, volume=1)
