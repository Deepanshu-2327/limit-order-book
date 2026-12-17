"""B-tree used as an ordered map, with the same interface as AVLTree.

Every non-root node holds between t-1 and 2t-1 keys. Each key has a value
and a weight, and every node keeps two subtree aggregates:

    size   = number of keys in the subtree
    total  = sum of weights in the subtree

Insertion splits a node when it reaches 2t keys. Deletion swaps an internal
key with its successor, removes it from a leaf, then fixes underflow by
borrowing from a sibling or merging. These rules follow my COL1101 B-tree
solution; values and weights are carried alongside the keys here.
"""
from bisect import bisect_left


class BNode:
    __slots__ = ("keys", "vals", "wts", "children", "parent", "size", "total")

    def __init__(self):
        self.keys = []
        self.vals = []
        self.wts = []
        self.children = []      # empty for a leaf, else len(keys) + 1
        self.parent = None
        self.size = 0
        self.total = 0


def _pull(n):
    """Recompute size and total of n from its own keys and its children."""
    size = len(n.keys)
    total = sum(n.wts)
    for c in n.children:
        size += c.size
        total += c.total
    n.size = size
    n.total = total


def _pull_up(n):
    while n is not None:
        _pull(n)
        n = n.parent


class BTree:
    def __init__(self, t=16):
        if t < 2:
            raise ValueError("minimum degree t must be at least 2")
        self.t = t
        self.root = None

    # ------------------------------------------------------------ basics
    def __len__(self):
        return self.root.size if self.root is not None else 0

    def total_weight(self):
        return self.root.total if self.root is not None else 0

    def height(self):
        h, n = 0, self.root
        while n is not None:
            h += 1
            n = n.children[0] if n.children else None
        return h

    def _find(self, key):
        """(node, index) holding key, or (leaf, insert position) if absent,
        with found flag."""
        n = self.root
        while True:
            i = bisect_left(n.keys, key)
            if i < len(n.keys) and n.keys[i] == key:
                return n, i, True
            if not n.children:
                return n, i, False
            n = n.children[i]

    def get(self, key, default=None):
        if self.root is None:
            return default
        n, i, found = self._find(key)
        return n.vals[i] if found else default

    def __contains__(self, key):
        return self.root is not None and self._find(key)[2]

    # ------------------------------------------------------------ insert
    def insert(self, key, value, weight=0):
        """Insert key, overwriting value and weight if it already exists."""
        if self.root is None:
            r = BNode()
            r.keys, r.vals, r.wts = [key], [value], [weight]
            _pull(r)
            self.root = r
            return
        n, i, found = self._find(key)
        if found:
            n.vals[i] = value
            n.wts[i] = weight
            _pull_up(n)
            return
        n.keys.insert(i, key)
        n.vals.insert(i, value)
        n.wts.insert(i, weight)
        _pull_up(n)
        self._split(n)

    def _split(self, n):
        t = self.t
        while len(n.keys) == 2 * t:
            right = BNode()
            right.keys, right.vals, right.wts = n.keys[t + 1:], n.vals[t + 1:], n.wts[t + 1:]
            mk, mv, mw = n.keys[t], n.vals[t], n.wts[t]
            n.keys, n.vals, n.wts = n.keys[:t], n.vals[:t], n.wts[:t]
            if n.children:
                right.children = n.children[t + 1:]
                n.children = n.children[:t + 1]
                for c in right.children:
                    c.parent = right
            _pull(n)
            _pull(right)

            p = n.parent
            if p is None:                       # the root split: tree grows
                p = BNode()
                p.children = [n]
                n.parent = p
                self.root = p
            idx = p.children.index(n)
            p.keys.insert(idx, mk)
            p.vals.insert(idx, mv)
            p.wts.insert(idx, mw)
            p.children.insert(idx + 1, right)
            right.parent = p
            _pull(p)        # totals above p did not change
            n = p

    # ------------------------------------------------------------ delete
    def set_weight(self, key, weight):
        if self.root is None:
            raise KeyError(key)
        n, i, found = self._find(key)
        if not found:
            raise KeyError(key)
        n.wts[i] = weight
        _pull_up(n)

    def delete(self, key):
        """Remove key. Returns True if it was present."""
        if self.root is None:
            return False
        n, i, found = self._find(key)
        if not found:
            return False
        if n.children:
            # Internal key: replace it with its successor, the smallest key
            # in the right subtree, and delete that from its leaf instead.
            leaf = n.children[i + 1]
            while leaf.children:
                leaf = leaf.children[0]
            n.keys[i], n.vals[i], n.wts[i] = leaf.keys[0], leaf.vals[0], leaf.wts[0]
            del leaf.keys[0], leaf.vals[0], leaf.wts[0]
        else:
            leaf = n
            del leaf.keys[i], leaf.vals[i], leaf.wts[i]
        _pull_up(leaf)
        self._fix_underflow(leaf)
        return True

    def _fix_underflow(self, v):
        t = self.t
        while v is not self.root and len(v.keys) < t - 1:
            p = v.parent
            idx = p.children.index(v)
            left = p.children[idx - 1] if idx > 0 else None
            right = p.children[idx + 1] if idx + 1 < len(p.children) else None

            if left is not None and len(left.keys) >= t:          # borrow from left
                v.keys.insert(0, p.keys[idx - 1])
                v.vals.insert(0, p.vals[idx - 1])
                v.wts.insert(0, p.wts[idx - 1])
                p.keys[idx - 1] = left.keys.pop()
                p.vals[idx - 1] = left.vals.pop()
                p.wts[idx - 1] = left.wts.pop()
                if left.children:
                    c = left.children.pop()
                    v.children.insert(0, c)
                    c.parent = v
                _pull(left)
                _pull(v)
                _pull(p)
                return

            if right is not None and len(right.keys) >= t:        # borrow from right
                v.keys.append(p.keys[idx])
                v.vals.append(p.vals[idx])
                v.wts.append(p.wts[idx])
                p.keys[idx] = right.keys.pop(0)
                p.vals[idx] = right.vals.pop(0)
                p.wts[idx] = right.wts.pop(0)
                if right.children:
                    c = right.children.pop(0)
                    v.children.append(c)
                    c.parent = v
                _pull(right)
                _pull(v)
                _pull(p)
                return

            # Merge with a sibling, pulling the separator key down from p.
            if left is not None:
                a, b, sep = left, v, idx - 1
            else:
                a, b, sep = v, right, idx
            a.keys += [p.keys.pop(sep)] + b.keys
            a.vals += [p.vals.pop(sep)] + b.vals
            a.wts += [p.wts.pop(sep)] + b.wts
            for c in b.children:
                c.parent = a
            a.children += b.children
            p.children.pop(sep + 1)
            _pull(a)
            _pull(p)
            if p is self.root and not p.keys:     # root emptied: tree shrinks
                self.root = a
                a.parent = None
                return
            v = p
        if v is self.root and not v.keys:
            self.root = None

    # --------------------------------------------------- order statistics
    def min_item(self):
        n = self.root
        if n is None:
            return None
        while n.children:
            n = n.children[0]
        return n.keys[0], n.vals[0]

    def max_item(self):
        n = self.root
        if n is None:
            return None
        while n.children:
            n = n.children[-1]
        return n.keys[-1], n.vals[-1]

    def rank(self, key):
        """Number of keys strictly smaller than key."""
        r = 0
        n = self.root
        while n is not None:
            i = bisect_left(n.keys, key)
            r += i
            if n.children:
                for j in range(i):
                    r += n.children[j].size
            if i < len(n.keys) and n.keys[i] == key:
                if n.children:
                    r += n.children[i].size
                return r
            n = n.children[i] if n.children else None
        return r

    def weight_below(self, key):
        """Sum of weights of keys strictly smaller than key."""
        w = 0
        n = self.root
        while n is not None:
            i = bisect_left(n.keys, key)
            w += sum(n.wts[:i])
            if n.children:
                for j in range(i):
                    w += n.children[j].total
            if i < len(n.keys) and n.keys[i] == key:
                if n.children:
                    w += n.children[i].total
                return w
            n = n.children[i] if n.children else None
        return w

    def kth(self, k):
        """k-th smallest (key, value), 1-indexed, or None if out of range."""
        if k < 1 or k > len(self):
            return None
        n = self.root
        while True:
            if not n.children:
                return n.keys[k - 1], n.vals[k - 1]
            for i, c in enumerate(n.children):
                if k <= c.size:
                    n = c
                    break
                k -= c.size
                if k == 1 and i < len(n.keys):
                    return n.keys[i], n.vals[i]
                k -= 1

    # ---------------------------------------------------------- iteration
    def range_items(self, lo, hi):
        if self.root is not None:
            yield from self._range(self.root, lo, hi)

    def _range(self, n, lo, hi):
        i = bisect_left(n.keys, lo)
        while True:
            if n.children:
                yield from self._range(n.children[i], lo, hi)
            if i == len(n.keys) or n.keys[i] > hi:
                return
            yield n.keys[i], n.vals[i]
            i += 1

    def items(self):
        if self.root is not None:
            yield from self._range(self.root, float("-inf"), float("inf"))
