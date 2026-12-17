"""Brute-force order book used as the test oracle.

Resting orders sit in a plain list; every operation scans it. This is
slow (O(n) per operation) but simple enough to trust by inspection.
"""
from lob.book import BUY, SELL, Trade


class ReferenceBook:
    def __init__(self):
        self.resting = []          # [order_id, side, price, qty, ts]
        self.trades = []
        self._next_id = 1
        self._next_ts = 1

    def _find(self, order_id):
        for o in self.resting:
            if o[0] == order_id:
                return o
        return None

    def _match(self, side, order_id, qty, limit):
        other = SELL if side == BUY else BUY
        new = []
        while qty > 0:
            cands = [o for o in self.resting if o[1] == other]
            if limit is not None:
                cands = [o for o in cands if (o[2] <= limit if side == BUY else o[2] >= limit)]
            if not cands:
                break
            # best price first, then oldest timestamp
            best = min(cands, key=lambda o: (o[2] if side == BUY else -o[2], o[4]))
            fill = min(qty, best[3])
            qty -= fill
            best[3] -= fill
            if side == BUY:
                new.append(Trade(order_id, best[0], best[2], fill))
            else:
                new.append(Trade(best[0], order_id, best[2], fill))
            if best[3] == 0:
                self.resting.remove(best)
        self.trades.extend(new)
        return new, qty

    def limit(self, side, price, qty, order_id=None, ts=None):
        if order_id is None:
            order_id = self._next_id
        self._next_id = max(self._next_id, order_id + 1)
        if ts is None:
            ts = self._next_ts
        self._next_ts = max(self._next_ts, ts + 1)
        trades, left = self._match(side, order_id, qty, price)
        if left > 0:
            self.resting.append([order_id, side, price, left, ts])
        return trades

    def market(self, side, qty, order_id=None):
        if order_id is None:
            order_id = self._next_id
        self._next_id = max(self._next_id, order_id + 1)
        return self._match(side, order_id, qty, None)[0]

    def cancel(self, order_id):
        o = self._find(order_id)
        if o is None:
            return False
        self.resting.remove(o)
        return True

    def modify(self, order_id, price=None, qty=None):
        o = self._find(order_id)
        if o is None:
            raise KeyError(order_id)
        new_price = o[2] if price is None else price
        new_qty = o[3] if qty is None else qty
        if new_qty <= 0:
            self.cancel(order_id)
            return []
        if new_price == o[2] and new_qty <= o[3]:
            o[3] = new_qty
            return []
        self.cancel(order_id)
        return self.limit(o[1], new_price, new_qty, order_id=order_id)

    # queries
    def _side(self, side):
        return [o for o in self.resting if o[1] == side]

    def best_bid(self):
        b = self._side(BUY)
        return max(o[2] for o in b) if b else None

    def best_ask(self):
        a = self._side(SELL)
        return min(o[2] for o in a) if a else None

    def volume(self, side, lo, hi):
        return sum(o[3] for o in self._side(side) if lo <= o[2] <= hi)

    def liquidity(self, side, lo, hi, t0, t1):
        sel = [o for o in self._side(side) if lo <= o[2] <= hi and t0 <= o[4] <= t1]
        return len(sel), sum(o[3] for o in sel)

    def depth(self, side, n=5):
        levels = {}
        for o in self._side(side):
            levels[o[2]] = levels.get(o[2], 0) + o[3]
        prices = sorted(levels, reverse=(side == BUY))[:n]
        return [(p, levels[p]) for p in prices]

    def snapshot(self):
        out = {}
        for side, key in ((BUY, "bids"), (SELL, "asks")):
            levels = {}
            for o in self._side(side):
                levels.setdefault(o[2], []).append((o[4], o[0], o[3]))
            prices = sorted(levels, reverse=(side == BUY))
            out[key] = [(p, sorted(levels[p])) for p in prices]
        return out
