"""Limit order book with price-time priority.

Layout of one side of the book (bids or asks):

    price tree   key = price,     value = time tree,  weight = shares at that price
      time tree  key = timestamp, value = Order,      weight = shares left in the order

Order-id index: a dict order_id -> Order, used by cancel and modify.

Because every node stores the total weight of its subtree, the volume
resting in any price range is two prefix sums on the price tree, and the
number of shares in a (price range x time range) box needs one rank-style
walk per price level in the range.
"""
from dataclasses import dataclass

from .trees import make_tree

BUY, SELL = "buy", "sell"


@dataclass(slots=True)
class Order:
    order_id: int
    side: str
    price: int
    qty: int          # shares still resting
    ts: int


@dataclass(frozen=True, slots=True)
class Trade:
    buy_id: int
    sell_id: int
    price: int        # always the resting (maker) order's price
    qty: int


class BookSide:
    """One side of the book: a price tree of time trees."""

    def __init__(self, is_bid, backend):
        self.is_bid = is_bid
        self.backend = backend
        self.levels = make_tree(backend)

    def __len__(self):                 # number of price levels
        return len(self.levels)

    def best(self):
        """Best (price, time tree): highest bid or lowest ask."""
        return self.levels.max_item() if self.is_bid else self.levels.min_item()

    def crosses(self, price, limit):
        """Can an incoming order with this limit trade at this resting price?"""
        if limit is None:
            return True
        return price >= limit if self.is_bid else price <= limit

    # ------------------------------------------------------------ updates
    def add(self, order):
        queue = self.levels.get(order.price)
        if queue is None:
            queue = make_tree(self.backend)
            queue.insert(order.ts, order, order.qty)
            self.levels.insert(order.price, queue, order.qty)
        else:
            if order.ts in queue:
                raise ValueError(f"timestamp {order.ts} already used at price {order.price}")
            queue.insert(order.ts, order, order.qty)
            self.levels.set_weight(order.price, queue.total_weight())

    def remove(self, order):
        queue = self.levels.get(order.price)
        queue.delete(order.ts)
        if len(queue) == 0:
            self.levels.delete(order.price)        # depleted level disappears
        else:
            self.levels.set_weight(order.price, queue.total_weight())

    def reduce(self, order, new_qty):
        """Shrink an order in place; it keeps its time priority."""
        order.qty = new_qty
        queue = self.levels.get(order.price)
        queue.set_weight(order.ts, new_qty)
        self.levels.set_weight(order.price, queue.total_weight())

    def match(self, qty, limit, on_fill):
        """Consume up to qty shares, best price first and oldest first within
        a price, stopping at limit (None = no limit). on_fill(order, shares)
        is called for every fill. Returns the shares left unfilled.

        Cost: O((L + 1) * h_price + M * h_time), where L = levels emptied
        and M = resting orders touched."""
        while qty > 0:
            best = self.best()
            if best is None or not self.crosses(best[0], limit):
                break
            price, queue = best
            while qty > 0 and len(queue) > 0:
                ts, order = queue.min_item()
                fill = order.qty if order.qty < qty else qty
                qty -= fill
                order.qty -= fill
                on_fill(order, fill)
                if order.qty == 0:
                    queue.delete(ts)
                else:
                    queue.set_weight(ts, order.qty)
            if len(queue) == 0:
                self.levels.delete(price)
            else:
                self.levels.set_weight(price, queue.total_weight())
        return qty

    # ------------------------------------------------------------ queries
    def volume(self, p_low, p_high):
        """Shares resting at prices in [p_low, p_high]. O(h_price)."""
        if p_low > p_high:
            return 0
        return self.levels.weight_below(p_high + 1) - self.levels.weight_below(p_low)

    def box(self, p_low, p_high, t_start, t_end):
        """(orders, shares) with price in [p_low, p_high] and timestamp in
        [t_start, t_end]. Pruned walk over the price tree, then two rank
        queries per level: O(h_price + K * h_time) for K levels in range."""
        orders = shares = 0
        for _, queue in self.levels.range_items(p_low, p_high):
            orders += queue.rank(t_end + 1) - queue.rank(t_start)
            shares += queue.weight_below(t_end + 1) - queue.weight_below(t_start)
        return orders, shares

    def depth(self, n):
        """Top n levels as [(price, shares)], best first. O(n * h_price)."""
        out = []
        size = len(self.levels)
        for j in range(min(n, size)):
            k = size - j if self.is_bid else j + 1
            price, queue = self.levels.kth(k)
            out.append((price, queue.total_weight()))
        return out

    def snapshot(self):
        """Full side as [(price, [(ts, order_id, qty), ...])], best price first."""
        levels = [(p, [(o.ts, o.order_id, o.qty) for _, o in q.items()])
                  for p, q in self.levels.items()]
        return levels[::-1] if self.is_bid else levels


class OrderBook:
    def __init__(self, backend="avl"):
        self.backend = backend
        self.bids = BookSide(True, backend)
        self.asks = BookSide(False, backend)
        self.orders = {}          # order_id -> resting Order
        self.trades = []          # every fill, in execution order
        self._next_id = 1
        self._next_ts = 1

    def _side(self, side):
        if side == BUY:
            return self.bids
        if side == SELL:
            return self.asks
        raise ValueError(f"side must be {BUY!r} or {SELL!r}")

    def _opposite(self, side):
        return self.asks if side == BUY else self.bids

    def _execute(self, side, order_id, qty, limit):
        """Match an incoming order against the other side; return trades and
        the unfilled quantity."""
        new_trades = []

        def on_fill(resting, fill):
            if side == BUY:
                t = Trade(order_id, resting.order_id, resting.price, fill)
            else:
                t = Trade(resting.order_id, order_id, resting.price, fill)
            new_trades.append(t)
            if resting.qty == 0:
                del self.orders[resting.order_id]

        left = self._opposite(side).match(qty, limit, on_fill)
        self.trades.extend(new_trades)
        return new_trades, left

    # ---------------------------------------------------------- orders
    def limit(self, side, price, qty, order_id=None, ts=None):
        """Submit a limit order. It trades against any crossing orders on the
        other side; whatever is left rests in the book.
        Returns the list of trades it caused."""
        self._side(side)
        if qty <= 0:
            raise ValueError("quantity must be positive")
        if order_id is None:
            order_id = self._next_id
        if order_id in self.orders:
            raise ValueError(f"order id {order_id} is already resting")
        self._next_id = max(self._next_id, order_id + 1)
        if ts is None:
            ts = self._next_ts
        self._next_ts = max(self._next_ts, ts + 1)

        trades, left = self._execute(side, order_id, qty, price)
        if left > 0:
            order = Order(order_id, side, price, left, ts)
            self._side(side).add(order)
            self.orders[order_id] = order
        return trades

    def market(self, side, qty, order_id=None):
        """Submit a market order: trade up to qty shares at the best prices
        available. Any unfilled part is dropped. Returns the trades."""
        self._side(side)
        if order_id is None:
            order_id = self._next_id
        self._next_id = max(self._next_id, order_id + 1)
        trades, _ = self._execute(side, order_id, qty, None)
        return trades

    def cancel(self, order_id):
        """Remove a resting order. Returns True if it was resting."""
        order = self.orders.pop(order_id, None)
        if order is None:
            return False
        self._side(order.side).remove(order)
        return True

    def modify(self, order_id, price=None, qty=None):
        """Change a resting order's price and/or size.

        Same price and a smaller size: reduced in place and keeps its time
        priority. Anything else: cancel and resubmit with a new timestamp
        (so it may trade immediately). Returns the trades caused."""
        order = self.orders.get(order_id)
        if order is None:
            raise KeyError(order_id)
        new_price = order.price if price is None else price
        new_qty = order.qty if qty is None else qty
        if new_qty <= 0:
            self.cancel(order_id)
            return []
        if new_price == order.price and new_qty <= order.qty:
            if new_qty < order.qty:
                self._side(order.side).reduce(order, new_qty)
            return []
        self.cancel(order_id)
        return self.limit(order.side, new_price, new_qty, order_id=order_id)

    # ---------------------------------------------------------- queries
    def best_bid(self):
        b = self.bids.best()
        return b[0] if b else None

    def best_ask(self):
        a = self.asks.best()
        return a[0] if a else None

    def spread(self):
        b, a = self.best_bid(), self.best_ask()
        return None if b is None or a is None else a - b

    def depth(self, side, n=5):
        return self._side(side).depth(n)

    def volume(self, side, p_low, p_high):
        return self._side(side).volume(p_low, p_high)

    def liquidity(self, side, p_low, p_high, t_start, t_end):
        """(orders, shares) resting with price in [p_low, p_high] and
        timestamp in [t_start, t_end]."""
        return self._side(side).box(p_low, p_high, t_start, t_end)

    def snapshot(self):
        return {"bids": self.bids.snapshot(), "asks": self.asks.snapshot()}
