"""Choose the tree used for price levels and time queues.

All backends are ordered maps with the same interface:
    len, total_weight, height, get, insert, delete, set_weight,
    min_item, max_item, rank, weight_below, kth, range_items, items
"""
from .avl import AVLTree
from .btree import BTree

BACKENDS = ("avl", "btree", "bst")


def make_tree(backend):
    if backend == "avl":
        return AVLTree()
    if backend == "bst":                 # unbalanced baseline
        return AVLTree(balanced=False)
    if backend == "btree":
        return BTree(t=16)
    if backend.startswith("btree"):      # e.g. "btree4" for t = 4
        return BTree(t=int(backend[5:]))
    raise ValueError(f"unknown backend {backend!r}; choose from {BACKENDS}")
