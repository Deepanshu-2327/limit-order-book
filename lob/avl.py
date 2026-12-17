"""Augmented AVL tree used as an ordered map.

Every node stores a key, a value and a non-negative weight. Besides the
usual height, each node keeps two subtree aggregates:

    size   = number of keys in the subtree
    total  = sum of weights in the subtree

These two numbers are what make rank / k-th / "how much volume is below
price p" queries run in O(h) instead of O(n).

The rotate / rebalance / update-ancestors scheme comes from my COL1101 AVL
and Pokedex solutions. With balanced=False no rotations are done, which
gives the plain (unbalanced) BST from the original order-book assignment.
That version is kept only as a baseline for the benchmarks.
"""


class Node:
    __slots__ = ("key", "value", "weight", "left", "right", "parent",
                 "height", "size", "total")

    def __init__(self, key, value, weight):
        self.key = key
        self.value = value
        self.weight = weight
        self.left = None
        self.right = None
        self.parent = None
        self.height = 1
        self.size = 1
        self.total = weight


def _height(node):
    return node.height if node is not None else 0


class AVLTree:
    def __init__(self, balanced=True):
        self.root = None
        self.balanced = balanced

    # ------------------------------------------------------------ basics
    def __len__(self):
        return self.root.size if self.root is not None else 0

    def total_weight(self):
        return self.root.total if self.root is not None else 0

    def height(self):
        return _height(self.root)

    def _pull(self, node):
        """Recompute height, size and total of one node from its children."""
        l, r = node.left, node.right
        lh = l.height if l is not None else 0
        rh = r.height if r is not None else 0
        node.height = 1 + (lh if lh > rh else rh)
        node.size = 1 + (l.size if l is not None else 0) + (r.size if r is not None else 0)
        node.total = node.weight + (l.total if l is not None else 0) + (r.total if r is not None else 0)

    def _fix_up(self, node):
        """Walk from node to the root, updating aggregates and rebalancing."""
        while node is not None:
            self._pull(node)
            if self.balanced:
                node = self._rebalance(node)
            node = node.parent

    def _refresh_up(self, node):
        """Same walk without rotations (used when only a weight changed)."""
        while node is not None:
            self._pull(node)
            node = node.parent

    # --------------------------------------------------------- rotations
    def _replace_child(self, parent, old, new):
        if parent is None:
            self.root = new
        elif parent.left is old:
            parent.left = new
        else:
            parent.right = new
        if new is not None:
            new.parent = parent

    def _rotate_left(self, x):
        y = x.right
        self._replace_child(x.parent, x, y)
        x.right = y.left
        if y.left is not None:
            y.left.parent = x
        y.left = x
        x.parent = y
        self._pull(x)
        self._pull(y)
        return y

    def _rotate_right(self, x):
        y = x.left
        self._replace_child(x.parent, x, y)
        x.left = y.right
        if y.right is not None:
            y.right.parent = x
        y.right = x
        x.parent = y
        self._pull(x)
        self._pull(y)
        return y

    def _rebalance(self, node):
        """Fix node if its children differ in height by 2.
        Returns whichever node is now at node's old position."""
        lh, rh = _height(node.left), _height(node.right)
        if lh > rh + 1:
            if _height(node.left.left) < _height(node.left.right):
                self._rotate_left(node.left)          # left-right case
            return self._rotate_right(node)
        if rh > lh + 1:
            if _height(node.right.right) < _height(node.right.left):
                self._rotate_right(node.right)        # right-left case
            return self._rotate_left(node)
        return node

    # ------------------------------------------------------ point access
    def _find(self, key):
        node = self.root
        while node is not None:
            if key == node.key:
                return node
            node = node.left if key < node.key else node.right
        return None

    def get(self, key, default=None):
        node = self._find(key)
        return node.value if node is not None else default

    def __contains__(self, key):
        return self._find(key) is not None

    def insert(self, key, value, weight=0):
        """Insert key. If key is already present its value and weight are
        overwritten."""
        if self.root is None:
            self.root = Node(key, value, weight)
            return
        node = self.root
        while True:
            if key == node.key:
                node.value = value
                node.weight = weight
                self._refresh_up(node)
                return
            nxt = node.left if key < node.key else node.right
            if nxt is None:
                break
            node = nxt
        new = Node(key, value, weight)
        new.parent = node
        if key < node.key:
            node.left = new
        else:
            node.right = new
        self._fix_up(node)

    def set_weight(self, key, weight):
        node = self._find(key)
        if node is None:
            raise KeyError(key)
        node.weight = weight
        self._refresh_up(node)

    def delete(self, key):
        """Remove key. Returns True if it was present."""
        node = self._find(key)
        if node is None:
            return False
        if node.left is not None and node.right is not None:
            # Two children: copy the successor's entry here, then remove the
            # successor instead (it has no left child). The value is copied
            # too; forgetting that was the bug in the original assignment.
            succ = node.right
            while succ.left is not None:
                succ = succ.left
            node.key, node.value, node.weight = succ.key, succ.value, succ.weight
            node = succ
        child = node.left if node.left is not None else node.right
        parent = node.parent
        self._replace_child(parent, node, child)
        node.parent = node.left = node.right = None
        self._fix_up(parent)
        return True

    # --------------------------------------------------- order statistics
    def min_item(self):
        node = self.root
        if node is None:
            return None
        while node.left is not None:
            node = node.left
        return node.key, node.value

    def max_item(self):
        node = self.root
        if node is None:
            return None
        while node.right is not None:
            node = node.right
        return node.key, node.value

    def rank(self, key):
        """Number of keys strictly smaller than key."""
        r = 0
        node = self.root
        while node is not None:
            if key <= node.key:
                node = node.left
            else:
                r += (node.left.size if node.left is not None else 0) + 1
                node = node.right
        return r

    def weight_below(self, key):
        """Sum of weights of keys strictly smaller than key."""
        w = 0
        node = self.root
        while node is not None:
            if key <= node.key:
                node = node.left
            else:
                w += (node.left.total if node.left is not None else 0) + node.weight
                node = node.right
        return w

    def kth(self, k):
        """k-th smallest (key, value), 1-indexed, or None if out of range."""
        if k < 1 or k > len(self):
            return None
        node = self.root
        while True:
            left = node.left.size if node.left is not None else 0
            if k == left + 1:
                return node.key, node.value
            if k <= left:
                node = node.left
            else:
                k -= left + 1
                node = node.right

    # ---------------------------------------------------------- iteration
    def range_items(self, lo, hi):
        """(key, value) pairs with lo <= key <= hi in ascending order.
        Pruned in-order walk: branches outside [lo, hi] are never entered,
        so it costs O(h + K) for K results."""
        stack = []
        node = self.root
        while stack or node is not None:
            while node is not None:
                if node.key < lo:
                    node = node.right
                else:
                    stack.append(node)
                    node = node.left
            if not stack:
                return
            node = stack.pop()
            if node.key > hi:
                return
            yield node.key, node.value
            node = node.right

    def items(self):
        stack = []
        node = self.root
        while stack or node is not None:
            while node is not None:
                stack.append(node)
                node = node.left
            node = stack.pop()
            yield node.key, node.value
            node = node.right
