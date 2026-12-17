"""Benchmarks for the three tree backends.

1. Scaling: N orders added to the book with exchange-assigned timestamps,
   which always increase. Two shapes:
     queue  - every order at one price (a deep queue at the best bid)
     ladder - every order at a new, higher price
   Increasing keys are the worst case for an unbalanced BST.
2. Mixed workloads: a random-walk market with limit, market, cancel,
   modify and query operations; throughput and per-operation latency.
   'balanced' keeps the book small, 'deep' lets queues grow long.

    python bench/benchmark.py            # writes results/bench.json
"""
import argparse
import json
import platform
import random
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from lob import BUY, SELL, OrderBook  # noqa: E402

BACKENDS = ["avl", "btree", "bst"]
SIZES = [1_000, 2_000, 5_000, 10_000, 20_000, 50_000, 100_000]
BST_LIMIT = 20_000          # past this the unbalanced tree takes minutes


def scaling(shape, n, backend):
    book = OrderBook(backend)
    start = time.perf_counter()
    if shape == "queue":
        for _ in range(n):
            book.limit(BUY, 100, 1)
    else:
        for i in range(n):
            book.limit(BUY, 100 + i, 1)
    add_s = time.perf_counter() - start
    side = book.bids
    if shape == "queue":
        height = side.levels.get(100).height()
    else:
        height = side.levels.height()
    start = time.perf_counter()
    book.market(SELL, n)                    # sweep everything
    sweep_s = time.perf_counter() - start
    assert book.best_bid() is None
    return {"n": n, "add_us_per_order": 1e6 * add_s / n,
            "sweep_us_per_order": 1e6 * sweep_s / n, "tree_height": height}


PROFILES = {
    # name: (P(limit), P(cancel), P(modify), P(market)); the rest are queries
    "balanced": (0.60, 0.25, 0.05, 0.07),   # book stays small
    "deep":     (0.70, 0.12, 0.05, 0.03),   # book keeps growing, long queues
}


def mixed_stream(n_ops, profile="balanced", seed=7):
    p_lim, p_can, p_mod, p_mkt = PROFILES[profile]
    rng = random.Random(seed)
    mid = 10_000
    live = []
    next_id = 1
    for _ in range(n_ops):
        mid += rng.choice((-1, 0, 0, 1))
        r = rng.random()
        side = BUY if rng.random() < 0.5 else SELL
        if r < p_lim:
            # mostly passive orders near the mid, about 10% marketable
            off = int(rng.expovariate(1 / 8))
            if rng.random() < 0.1:
                off = -rng.randint(0, 3)
            price = mid - 1 - off if side == BUY else mid + 1 + off
            yield "limit", (side, price, rng.randint(1, 100), next_id)
            live.append(next_id)
            next_id += 1
        elif r < p_lim + p_can and live:
            yield "cancel", (live.pop(rng.randrange(len(live))),)
        elif r < p_lim + p_can + p_mod and live:
            yield "modify", (rng.choice(live), None, rng.randint(1, 100))
        elif r < p_lim + p_can + p_mod + p_mkt:
            yield "market", (side, rng.randint(1, 300), next_id)
            next_id += 1
        else:
            yield "volume", (side, mid - 20, mid + 20)


def mixed(backend, n_ops, profile):
    ops = list(mixed_stream(n_ops, profile))
    book = OrderBook(backend)
    lat = {}
    calls = {name: getattr(book, name) for name in ("limit", "market", "cancel", "modify", "volume")}
    clock = time.perf_counter_ns
    start = time.perf_counter()
    for name, args in ops:
        if name == "modify" and args[0] not in book.orders:
            continue
        t0 = clock()
        calls[name](*args)
        lat.setdefault(name, []).append(clock() - t0)
    wall = time.perf_counter() - start
    done = sum(len(v) for v in lat.values())
    out = {"ops": done, "seconds": round(wall, 2), "ops_per_sec": round(done / wall),
           "trades": len(book.trades), "resting_orders": len(book.orders),
           "price_levels": len(book.bids) + len(book.asks)}
    allv = sorted(x for v in lat.values() for x in v)
    out["p50_us"] = round(allv[len(allv) // 2] / 1000, 2)
    out["p99_us"] = round(allv[int(len(allv) * 0.99)] / 1000, 2)
    out["max_us"] = round(allv[-1] / 1000, 1)
    out["per_op"] = {}
    for name, v in lat.items():
        v.sort()
        out["per_op"][name] = {"count": len(v), "p50_us": round(v[len(v) // 2] / 1000, 2),
                               "p99_us": round(v[int(len(v) * 0.99)] / 1000, 2)}
    heights = [q.height() for s in (book.bids, book.asks) for _, q in s.levels.items()]
    out["max_time_tree_height"] = max(heights) if heights else 0
    out["max_queue_length"] = max((len(q) for s in (book.bids, book.asks)
                                   for _, q in s.levels.items()), default=0)
    out["price_tree_heights"] = [book.bids.levels.height(), book.asks.levels.height()]
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mixed-ops", type=int, default=300_000)
    ap.add_argument("--out", default="results/bench.json")
    a = ap.parse_args()
    res = {"machine": {"python": platform.python_version(), "cpu": platform.processor() or platform.machine()},
           "scaling": {}, "mixed": {}}
    for shape in ("queue", "ladder"):
        res["scaling"][shape] = {}
        for backend in BACKENDS:
            rows = []
            for n in SIZES:
                if backend == "bst" and n > BST_LIMIT:
                    break
                rows.append(scaling(shape, n, backend))
                print(shape, backend, rows[-1], flush=True)
            res["scaling"][shape][backend] = rows
    for profile in PROFILES:
        res["mixed"][profile] = {}
        for backend in BACKENDS:
            r = mixed(backend, a.mixed_ops, profile)
            res["mixed"][profile][backend] = r
            print("mixed", profile, backend, {k: v for k, v in r.items() if k != "per_op"}, flush=True)
    Path(a.out).parent.mkdir(exist_ok=True)
    with open(a.out, "w") as f:
        json.dump(res, f, indent=2)


if __name__ == "__main__":
    main()
