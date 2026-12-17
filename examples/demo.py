"""A short trading session showing every operation."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lob import BUY, SELL, OrderBook  # noqa: E402


def show(book):
    print("  asks:", list(reversed(book.depth(SELL, 5))))
    print("  bids:", book.depth(BUY, 5))
    print(f"  best bid {book.best_bid()}, best ask {book.best_ask()}, spread {book.spread()}\n")


book = OrderBook(backend="avl")

print("Resting orders arrive")
for side, price, qty in [(BUY, 99, 10), (BUY, 100, 5), (BUY, 100, 7), (BUY, 98, 20),
                         (SELL, 102, 8), (SELL, 103, 4), (SELL, 102, 3), (SELL, 105, 10)]:
    book.limit(side, price, qty)
show(book)

print("Buy 15 with limit 103: crosses the spread")
for t in book.limit(BUY, 103, 15):
    print("  ", t)
show(book)

print("Market sell 14: sweeps the best bids, oldest first")
for t in book.market(SELL, 14):
    print("  ", t)
show(book)

print("Cancel order 4, shrink order 1 to 6 shares (keeps its place)")
book.cancel(4)
book.modify(1, qty=6)
show(book)

print("Queries")
print("  bid volume in [98, 100]:", book.volume(BUY, 98, 100))
print("  bids placed at timestamps 1-3 within [98, 100] (orders, shares):",
      book.liquidity(BUY, 98, 100, 1, 3))
print("  trades so far:", len(book.trades))
