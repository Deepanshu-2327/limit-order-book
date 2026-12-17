"""Structural checks for the tree backends. Each raises AssertionError on
the first broken invariant."""
from lob.avl import AVLTree
from lob.btree import BTree


def check_avl(tree):
    def walk(node, lo, hi, parent):
        if node is None:
            return 0, 0, 0
        assert node.parent is parent, f"bad parent pointer at {node.key}"
        assert (lo is None or node.key > lo) and (hi is None or node.key < hi), "BST order broken"
        hl, sl, wl = walk(node.left, lo, node.key, node)
        hr, sr, wr = walk(node.right, node.key, hi, node)
        if tree.balanced:
            assert abs(hl - hr) <= 1, f"unbalanced at {node.key}"
        assert node.height == 1 + max(hl, hr), f"wrong height at {node.key}"
        assert node.size == 1 + sl + sr, f"wrong size at {node.key}"
        assert node.total == node.weight + wl + wr, f"wrong total at {node.key}"
        return node.height, node.size, node.total

    walk(tree.root, None, None, None)


def check_btree(tree):
    t = tree.t
    leaf_depths = set()

    def walk(n, lo, hi, depth, parent):
        assert n.parent is parent, "bad parent pointer"
        assert len(n.keys) == len(n.vals) == len(n.wts)
        assert n.keys == sorted(n.keys) and len(set(n.keys)) == len(n.keys)
        if n is not tree.root:
            assert t - 1 <= len(n.keys) <= 2 * t - 1, f"node has {len(n.keys)} keys"
        else:
            assert 1 <= len(n.keys) <= 2 * t - 1
        for k in n.keys:
            assert (lo is None or k > lo) and (hi is None or k < hi), "key out of range"
        size, total = len(n.keys), sum(n.wts)
        if not n.children:
            leaf_depths.add(depth)
        else:
            assert len(n.children) == len(n.keys) + 1
            bounds = [lo] + n.keys + [hi]
            for i, c in enumerate(n.children):
                s, w = walk(c, bounds[i], bounds[i + 1], depth + 1, n)
                size += s
                total += w
        assert n.size == size, "wrong size"
        assert n.total == total, "wrong total"
        return size, total

    if tree.root is not None:
        walk(tree.root, None, None, 0, None)
        assert len(leaf_depths) == 1, "leaves at different depths"


def check_tree(tree):
    if isinstance(tree, AVLTree):
        check_avl(tree)
    elif isinstance(tree, BTree):
        check_btree(tree)
    else:
        raise TypeError(type(tree))


def check_book(book):
    """Every tree in the book is valid and every cached total matches."""
    for side in (book.bids, book.asks):
        check_tree(side.levels)
        for price, queue in side.levels.items():
            check_tree(queue)
            assert len(queue) > 0, f"empty level {price} left in the book"
            assert side.levels.get(price) is queue
        # price-level weights must equal their queue totals
        for price, queue in side.levels.items():
            lvl = side.levels.weight_below(price + 1) - side.levels.weight_below(price)
            assert lvl == queue.total_weight(), f"stale level weight at {price}"
    resting = {o.order_id for s in (book.bids, book.asks)
               for _, q in s.levels.items() for _, o in q.items()}
    assert resting == set(book.orders), "order-id index out of sync"
