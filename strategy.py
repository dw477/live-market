from collections import deque
from decimal import Decimal

from market import MINUTE

SHORT_WINDOW = 3
LONG_WINDOW = 8
INITIAL_CASH = Decimal("10000")
LOT = Decimal("0.01")


class MovingAverages:
    def __init__(self):
        self.closes = deque(maxlen=LONG_WINDOW)
        self.last_side = 0

    def add(self, start_ms, close):
        self.closes.append(close)
        if len(self.closes) < LONG_WINDOW:
            return None

        short_total = sum(list(self.closes)[-SHORT_WINDOW:])
        long_total = sum(self.closes)
        # Compare the numerators at a common denominator to preserve exact ties.
        difference = short_total * LONG_WINDOW - long_total * SHORT_WINDOW
        side = (difference > 0) - (difference < 0)
        crossover = None
        if side:
            if self.last_side and self.last_side != side:
                crossover = "up" if side > 0 else "down"
            self.last_side = side

        return dict(start_ms=start_ms, sma_short=float(short_total / SHORT_WINDOW),
                    sma_long=float(long_total / LONG_WINDOW), crossover=crossover)


def chart_indicators(rows):
    averages = MovingAverages()
    points = []
    for row in rows:
        if row["complete"]:
            point = averages.add(row["start_ms"], Decimal(str(row["close"])))
            if point:
                points.append(point)
    return points


class PaperStrategy:
    def __init__(self):
        self.averages = MovingAverages()
        self.cash = INITIAL_CASH
        self.position = Decimal(0)
        self.cost = Decimal(0)
        self.realized = Decimal(0)
        self.mark = Decimal(0)
        self.pending = None
        self.orders = []
        self.start_ms = None
        self.last_ms = None
        self.bars = 0

    def account(self):
        equity = self.cash + self.position * self.mark
        return dict(cash=float(self.cash), position=float(self.position), equity=float(equity),
                    realized=float(self.realized), unrealized=float(self.position * (self.mark - self.cost)),
                    return_pct=float(100 * (equity - INITIAL_CASH) / INITIAL_CASH))

    def fill(self, row):
        order = self.pending
        self.pending = None
        value = LOT * self.mark
        if order["side"] == "buy" and value > self.cash:
            order.update(status="rejected", reason="Insufficient cash")
            return order

        if order["side"] == "buy":
            self.cash -= value
            self.position = LOT
            self.cost = self.mark
        else:
            self.cash += value
            self.realized += LOT * (self.mark - self.cost)
            self.position = Decimal(0)
            self.cost = Decimal(0)
        order.update(status="filled", fill_ms=row["receipt_ms"], fill_price=float(self.mark),
                     fill_observation_id=row["id"], fill_candle_ms=row["start_ms"])
        return order

    def observe(self, row):
        start_ms, receipt_ms = row["start_ms"], row["receipt_ms"]
        if (not row["complete"] or receipt_ms < start_ms + MINUTE
                or (self.last_ms is not None and start_ms <= self.last_ms)):
            return None

        if self.start_ms is None:
            self.start_ms = start_ms
        self.last_ms = start_ms
        self.bars += 1
        self.mark = Decimal(str(row["close"]))
        changes = []
        if self.pending and start_ms >= self.pending["order_ms"]:
            changes.append(self.fill(row))

        point = self.averages.add(start_ms, self.mark)
        if point and point["crossover"]:
            side = "buy" if point["crossover"] == "up" else "sell"
            if self.pending and self.pending["side"] != side:
                self.pending.update(status="cancelled", reason="Opposite crossover")
                changes.append(self.pending)
                self.pending = None
            if not self.pending and ((side == "buy") == (not self.position)):
                self.pending = dict(id=len(self.orders) + 1, side=side, quantity=float(LOT),
                                    status="pending", signal_ms=receipt_ms, order_ms=receipt_ms,
                                    signal_price=float(self.mark), signal_observation_id=row["id"],
                                    signal_candle_ms=start_ms)
                self.orders.append(self.pending)
                changes.append(self.pending)

        return dict(indicator=point, account=self.account(), orders=[dict(order) for order in changes])

    def results(self):
        return dict(start_ms=self.start_ms, end_ms=self.last_ms, bars=self.bars,
                    account=self.account(), orders=self.orders)
