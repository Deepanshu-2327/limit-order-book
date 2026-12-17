"""Differential testing: run the same random operation stream through the
engine and the brute-force reference, and compare every result.

    python -m tests.fuzz --ops 1000000      # the long run quoted in the README
"""
import argparse
import json
import random
import time

from lob import BUY, SELL, OrderBook
from tests.invariants import check_book
from tests.reference import ReferenceBook


def random_stream(seed, n_ops, n_prices=12, jumbled_ts=False):
    """Yield (method, args) tuples. Keeps the book small so the O(n)
    reference stays fast, while still producing deep queues, crossing
    orders and many emptied levels."""
    rng = random.Random(seed)
    live = []                                   # ids we believe may be resting
    ts_pool = list(range(1, 4 * n_ops + 10))
    if jumbled_ts:
        rng.shuffle(ts_pool)                    # out-of-order timestamps
    ts_iter = iter(ts_pool)
    next_id = 1
    mid = 100
    for _ in range(n_ops):
        r = rng.random()
        side = BUY if rng.random() < 0.5 else SELL
        if r < 0.45:
            # limit orders around the mid; some cross the spread
            offset = rng.randint(-n_prices // 2, n_prices // 2)
            price = mid - offset if side == BUY else mid + offset
            ts = next(ts_iter) if jumbled_ts else None
            yield "limit", (side, price, rng.randint(1, 5), next_id, ts)
            live.append(next_id)
            next_id += 1
        elif r < 0.55:
            yield "market", (side, rng.randint(1, 12), next_id)
            next_id += 1
        elif r < 0.68 and live:
            yield "cancel", (live.pop(rng.randrange(len(live))),)
        elif r < 0.75 and live:
            oid = rng.choice(live)
            choice = rng.random()
            if choice < 0.4:
                args = (oid, None, rng.randint(0, 5))                 # size change
            elif choice < 0.8:
                args = (oid, mid + rng.randint(-n_prices, n_prices), None)  # price change
            else:
                args = (oid, mid + rng.randint(-n_prices, n_prices), rng.randint(1, 5))
            yield "modify", args
        elif r < 0.85:
            lo = mid - n_prices + rng.randint(0, 2 * n_prices)
            hi = lo + rng.randint(0, n_prices)
            yield "volume", (side, lo, hi)
        elif r < 0.95:
            lo = mid - n_prices + rng.randint(0, 2 * n_prices)
            hi = lo + rng.randint(0, n_prices)
            t0 = rng.randint(0, 4 * n_ops)
            yield "liquidity", (side, lo, hi, t0, t0 + rng.randint(0, 4 * n_ops))
        else:
            yield "depth", (side, rng.randint(1, 6))
        if rng.random() < 0.01:
            mid += rng.choice((-1, 1))          # slow drift of the mid price


def run(backend, seed, n_ops, jumbled_ts=False, snapshot_every=1, check_every=50):
    """Return stats; raise AssertionError on the first disagreement."""
    book, ref = OrderBook(backend), ReferenceBook()
    stats = {"ops": 0, "trades": 0}
    for i, (method, args) in enumerate(random_stream(seed, n_ops, jumbled_ts=jumbled_ts)):
        if method == "modify" and args[0] not in book.orders:
            # the order traded away earlier: both must reject the modify
            assert ref._find(args[0]) is None, f"op {i}: id index disagrees"
            continue
        got = getattr(book, method)(*args)
        want = getattr(ref, method)(*args)
        assert got == want, f"seed {seed} op {i} {method}{args}: {got} != {want}"
        stats["ops"] += 1
        if method in ("limit", "market", "modify"):
            stats["trades"] += len(got)
        assert book.best_bid() == ref.best_bid() and book.best_ask() == ref.best_ask()
        if snapshot_every and i % snapshot_every == 0:
            assert book.snapshot() == ref.snapshot(), f"seed {seed} op {i}: books differ"
        if check_every and i % check_every == 0:
            check_book(book)
    assert book.snapshot() == ref.snapshot()
    assert book.trades == ref.trades
    check_book(book)
    return stats


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ops", type=int, default=1_000_000, help="total operations per backend")
    ap.add_argument("--per-seed", type=int, default=5_000)
    ap.add_argument("--backends", default="avl,btree,btree4,bst")
    ap.add_argument("--out", default="results/fuzz.json")
    a = ap.parse_args()
    report = {}
    for backend in a.backends.split(","):
        start = time.perf_counter()
        total = {"ops": 0, "trades": 0, "streams": 0}
        seed = 0
        while total["ops"] < a.ops:
            s = run(backend, seed, a.per_seed, jumbled_ts=(seed % 2 == 1),
                    snapshot_every=10, check_every=200)
            total["ops"] += s["ops"]
            total["trades"] += s["trades"]
            total["streams"] += 1
            seed += 1
        total["seconds"] = round(time.perf_counter() - start, 1)
        total["mismatches"] = 0     # run() raises on the first disagreement, so reaching here means none
        report[backend] = total
        print(backend, total, flush=True)
    with open(a.out, "w") as f:
        json.dump(report, f, indent=2)


if __name__ == "__main__":
    main()
