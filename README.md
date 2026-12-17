# Limit Order Book Matching Engine

[![tests](https://github.com/Deepanshu-2327/limit-order-book/actions/workflows/tests.yml/badge.svg)](https://github.com/Deepanshu-2327/limit-order-book/actions/workflows/tests.yml)

An exchange-style matching engine in pure Python, built on **nested augmented
balanced trees**. It supports buy and sell sides, orders of any size, limit
orders that cross the spread, market orders, cancel and modify by order id,
and range queries over price and time.

All three tree backends (AVL, B-tree, unbalanced BST) were checked against a
brute-force engine on **1,002,265 random operations each, with 0 mismatches**.
With 20,000 orders queued at one price, the AVL inserts an order in
**6.5 µs**, against **2,236 µs** for the unbalanced BST.

## How it works

An order book holds every buy (bid) and sell (ask) order that is waiting to
trade. Incoming orders are matched by **price-time priority**: the best price
first (highest bid, lowest ask), and at the same price, the oldest order
first. A trade always happens at the resting order's price.

Each side of the book is a tree of trees:

```
price tree    key = price      value = time tree    weight = shares at this price
  └ time tree key = timestamp  value = Order        weight = shares left in the order

order index   dict: order_id -> Order          (for cancel / modify)
```

Every tree node stores two subtree aggregates besides its height:
`size` (number of keys) and `total` (sum of weights). These are what turn
counting and volume questions into a single walk down the tree instead of a
scan over every order.

| Operation | What happens | Cost |
|---|---|---|
| `limit(side, price, qty)` | match against the other side while prices cross, rest the remainder | O(h_P + h_T) to rest, plus matching |
| `market(side, qty)` | take the best level's oldest order until filled; delete emptied levels | O((L+1)·h_P + M·h_T) |
| `cancel(id)` | dict lookup, delete from that price's time tree, delete the level if empty | O(h_P + h_T) |
| `modify(id, price, qty)` | same price and smaller size: shrink in place and keep priority; otherwise cancel and resubmit | O(h_P + h_T) |
| `best_bid()` / `best_ask()` | rightmost / leftmost node of the price tree | O(h_P) |
| `volume(side, p_lo, p_hi)` | two prefix sums of `total` on the price tree | O(h_P) |
| `liquidity(side, p_lo, p_hi, t_lo, t_hi)` | pruned walk over prices in range, two `rank` queries per level | O(h_P + K·h_T) |
| `depth(side, n)` | `kth` on the price tree, n times | O(n·h_P) |

h_P and h_T are the heights of the price tree and a time tree, L is the
number of price levels emptied, M the number of resting orders touched, and K
the number of price levels in the query range. For the AVL and the B-tree
every h is O(log n).

### Why balancing matters here

A real exchange stamps orders with its own clock, so **timestamps always
arrive in increasing order**. Inserting increasing keys into an unbalanced BST
builds a linked list: every new order walks past every older order at its
price. The original course assignment used shuffled timestamps, which hid
this. The scaling benchmark below shows the effect.

### Three backends, one interface

All three trees expose the same ordered-map interface (`insert`, `delete`,
`set_weight`, `min_item`, `max_item`, `rank`, `weight_below`, `kth`,
`range_items`), so the engine runs unchanged on any of them:

- `avl`: AVL tree with parent pointers and O(1) aggregate updates per rotation.
- `btree`: B-tree of minimum degree t = 16 (up to 31 keys per node).
- `bst`: the same code as the AVL with rotations switched off, kept as a baseline.

## Results

Measured on a 2-core cloud VM with Python 3.13 (`results/bench.json`).

![Insert cost vs book size](figures/scaling.png)

| Orders at one price | AVL | B-tree | Unbalanced BST |
|---|---|---|---|
| 1,000 | 4.9 µs/order (height 10) | 3.3 µs (height 3) | 98 µs (height 1,000) |
| 20,000 | 6.5 µs (height 15) | 6.3 µs (height 4) | 2,236 µs (height 20,000) |
| 100,000 | 9.4 µs (height 17) | 6.7 µs (height 4) | not run (would take minutes) |

![Mixed workload throughput](figures/mixed.png)

Mixed workload: a random-walk market with limit, market, cancel, modify and
volume-query operations (300,000 generated, ~287,000 executed).

| Profile | Backend | ops/s | p50 latency | p99 latency |
|---|---|---|---|---|
| balanced (~7k resting orders) | AVL | 189,088 | 4.9 µs | 21.1 µs |
| | B-tree | 245,275 | 3.4 µs | 17.3 µs |
| | unbalanced BST | 131,330 | 6.7 µs | 30.2 µs |
| deep (~18k resting orders) | AVL | 161,986 | 5.5 µs | 20.9 µs |
| | B-tree | 211,099 | 3.7 µs | 16.4 µs |
| | unbalanced BST | 91,327 | 8.2 µs | 47.6 µs |

The B-tree beats the AVL in Python even though both are O(log n). A B-tree
node holds up to 31 keys in a Python list and searches it with `bisect`,
which runs in C, so a lookup makes about 4 Python-level steps instead of
about 17. In C++ the gap would be much smaller.

The single worst latencies (tens of milliseconds) appear in every backend
and come from Python's garbage collector and occasional very large market
sweeps, not from the trees.

## How it was verified

- **Reference engine** (`tests/reference.py`): keeps resting orders in a plain
  list and finds the best order by scanning it. It is slow but simple enough
  to check by reading.
- **Differential testing** (`tests/fuzz.py`): random streams of limit, market,
  cancel, modify and query operations are run through both engines, and every
  returned trade list, cancel result, query answer and best price is
  compared. Half the streams use shuffled timestamps, as in the original
  assignment. Full book snapshots are compared every 10 operations.

  | Backend | Operations | Trades | Mismatches |
  |---|---|---|---|
  | AVL | 1,002,265 | 471,515 | 0 |
  | B-tree, t = 16 | 1,002,265 | 471,515 | 0 |
  | B-tree, t = 4 | 1,002,265 | 471,515 | 0 |
  | unbalanced BST | 1,002,265 | 471,515 | 0 |

- **Invariant checks** (`tests/invariants.py`), run during the random tests:
  BST order, AVL balance factors, heights, subtree sizes and totals, parent
  pointers, B-tree node fill and equal leaf depth, price-level weights equal
  to their queue totals, no empty levels left behind, and the order-id index
  matching the trees.
- **Unit tests** (`pytest`, 259 tests): each tree against a dict, plus
  hand-written cases for priority, crossing, partial fills, cancel/modify and
  queries.
- **Do the tests catch bugs?** Two bugs were planted on purpose. Taking the
  newest order instead of the oldest failed all 32 differential tests.
  Forgetting to copy a node's value during a two-child delete (a real bug in
  my original assignment code) failed 81 tests.

## Layout

```
lob/
  avl.py        augmented AVL tree (balanced=False gives the unbalanced BST)
  btree.py      augmented B-tree with the same interface
  trees.py      backend selection
  book.py       Order, Trade, BookSide (price tree of time trees), OrderBook
tests/
  reference.py  brute-force engine (the oracle)
  invariants.py structural checks for every tree
  fuzz.py       differential tester; `python -m tests.fuzz` runs the 1M-op check
  test_trees.py, test_book.py
bench/
  benchmark.py  scaling + mixed workloads -> results/bench.json
  plot.py       figures/scaling.png, figures/mixed.png
examples/demo.py
```

## How to run

Requires Python 3.10+. No dependencies for the engine; `pytest` and
`matplotlib` for tests and plots.

```bash
pip install -e ".[dev]"
python examples/demo.py                  # a short trading session
pytest -q                                # 259 tests, ~3 s
python -m tests.fuzz --ops 1000000       # differential run, ~15 s per backend
python bench/benchmark.py                # ~3 min, writes results/bench.json
python bench/plot.py
```

```python
from lob import OrderBook, BUY, SELL

book = OrderBook(backend="avl")          # or "btree", "bst"
book.limit(SELL, 101, 5)
book.limit(SELL, 102, 5)
trades = book.limit(BUY, 102, 8)         # fills 5 @ 101, then 3 @ 102
book.best_ask()                          # 102 (2 shares left)
```

## Limitations

- Single-threaded, in-memory Python. The numbers are for comparing data
  structures, not a claim about production exchange latency.
- Prices are integer ticks. No self-trade prevention, and no IOC/FOK or
  stop orders.

## Background and credits

This started as Problem 2 of an assignment in **COL1101 Programming with
Data Structures** (IIT Delhi, 2026, Profs. Ashish Chiplunkar and Tarun
Mangla): one-sided book, unit-size orders, unbalanced nested BSTs. The AVL
and B-tree code grew out of my other solutions in the same course (an
order-statistic AVL tree, a two-index "Pokédex" built on nested AVL trees,
and a B-tree with subtree sizes). This repository extends them into a full
two-sided engine. I used AI assistance for the extension, the tests and
the benchmarks.

MIT licence.
