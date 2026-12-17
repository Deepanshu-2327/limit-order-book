import pytest

from lob import BUY, SELL, OrderBook, Trade
from tests.fuzz import run
from tests.invariants import check_book

BACKENDS = ["avl", "btree", "btree2", "bst"]


@pytest.fixture(params=BACKENDS)
def book(request):
    return OrderBook(request.param)


def test_price_then_time_priority(book):
    book.limit(BUY, 100, 1, order_id=1, ts=5)
    book.limit(BUY, 100, 1, order_id=2, ts=2)      # older, same price
    book.limit(BUY, 101, 1, order_id=3, ts=8)
    book.limit(BUY, 101, 1, order_id=4, ts=3)
    book.limit(BUY, 101, 1, order_id=5, ts=7)
    assert book.depth(BUY) == [(101, 3), (100, 2)]
    trades = book.market(SELL, 4, order_id=9)
    assert [(t.buy_id, t.price) for t in trades] == [(4, 101), (5, 101), (3, 101), (2, 100)]
    assert book.snapshot()["bids"] == [(100, [(5, 1, 1)])]      # 101 level removed
    assert book.market(SELL, 10, order_id=10) == [Trade(1, 10, 100, 1)]   # partial fill, book empties
    assert book.best_bid() is None and book.liquidity(BUY, 0, 10**9, 0, 10**9) == (0, 0)


def test_crossing_limit_rests_remainder(book):
    book.limit(SELL, 102, 3, order_id=1)
    book.limit(SELL, 101, 2, order_id=2)
    trades = book.limit(BUY, 102, 10, order_id=3)
    assert trades == [Trade(3, 2, 101, 2), Trade(3, 1, 102, 3)]   # maker prices
    assert book.best_bid() == 102 and book.best_ask() is None
    assert book.orders[3].qty == 5


def test_non_crossing_limit_does_not_trade(book):
    book.limit(SELL, 105, 1)
    assert book.limit(BUY, 104, 1) == []
    assert book.spread() == 1


def test_cancel_and_modify(book):
    book.limit(BUY, 100, 5, order_id=1)
    book.limit(BUY, 100, 5, order_id=2)
    book.modify(1, qty=2)                       # shrink: keeps priority
    assert book.market(SELL, 1, order_id=8)[0].buy_id == 1
    book.modify(1, qty=10)                      # grow: goes to the back
    assert book.market(SELL, 1, order_id=9)[0].buy_id == 2
    assert book.cancel(2) and not book.cancel(2)
    trades = book.modify(1, price=90)
    assert trades == [] and book.best_bid() == 90
    book.limit(SELL, 95, 1, order_id=11)
    assert book.modify(1, price=96) == [Trade(1, 11, 95, 1)]   # repriced through the ask
    check_book(book)


def test_queries(book):
    for i, (p, q) in enumerate([(100, 1), (100, 2), (101, 4), (103, 8)]):
        book.limit(BUY, p, q, ts=10 * (i + 1))
    assert book.volume(BUY, 100, 101) == 7
    assert book.volume(BUY, 102, 102) == 0
    assert book.liquidity(BUY, 100, 103, 15, 40) == (3, 14)
    assert book.depth(BUY, 2) == [(103, 8), (101, 4)]


def test_rejects_bad_input(book):
    with pytest.raises(ValueError):
        book.limit("hold", 100, 1)
    with pytest.raises(ValueError):
        book.limit(BUY, 100, 0)
    book.limit(BUY, 100, 1, order_id=7)
    with pytest.raises(ValueError):
        book.limit(BUY, 100, 1, order_id=7)
    with pytest.raises(KeyError):
        book.modify(12345, qty=1)


@pytest.mark.parametrize("backend", BACKENDS)
@pytest.mark.parametrize("seed", range(8))
def test_matches_reference_engine(backend, seed):
    run(backend, seed, 1500, jumbled_ts=bool(seed % 2), snapshot_every=1, check_every=25)
