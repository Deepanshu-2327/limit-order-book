import random

import pytest

from lob import make_tree
from tests.invariants import check_tree

BACKENDS = ["avl", "bst", "btree", "btree2", "btree3"]


class SortedDict:
    """Trivially correct ordered map to compare against."""

    def __init__(self):
        self.d = {}

    def insert(self, k, v, w):
        self.d[k] = (v, w)

    def delete(self, k):
        return self.d.pop(k, None) is not None


@pytest.mark.parametrize("backend", BACKENDS)
@pytest.mark.parametrize("seed", range(40))
def test_random_operations(backend, seed):
    rng = random.Random(seed)
    tree, ref = make_tree(backend), SortedDict()
    for _ in range(rng.randint(1, 400)):
        k = rng.randint(0, 150)
        r = rng.random()
        if r < 0.5:
            w = rng.randint(0, 9)
            tree.insert(k, f"v{k}", w)
            ref.insert(k, f"v{k}", w)
        elif r < 0.8:
            assert tree.delete(k) == ref.delete(k)
        elif k in ref.d:
            w = rng.randint(0, 9)
            tree.set_weight(k, w)
            ref.d[k] = (ref.d[k][0], w)

        keys = sorted(ref.d)
        q = rng.randint(-5, 160)
        assert len(tree) == len(keys)
        assert tree.total_weight() == sum(w for _, w in ref.d.values())
        assert tree.rank(q) == sum(1 for x in keys if x < q)
        assert tree.weight_below(q) == sum(ref.d[x][1] for x in keys if x < q)
        kk = rng.randint(0, len(keys) + 1)
        want = (keys[kk - 1], ref.d[keys[kk - 1]][0]) if 1 <= kk <= len(keys) else None
        assert tree.kth(kk) == want
        assert tree.get(q) == (ref.d[q][0] if q in ref.d else None)
        lo, hi = sorted((rng.randint(-5, 160), rng.randint(-5, 160)))
        assert [k for k, _ in tree.range_items(lo, hi)] == [x for x in keys if lo <= x <= hi]
        assert tree.min_item() == ((keys[0], ref.d[keys[0]][0]) if keys else None)
        assert tree.max_item() == ((keys[-1], ref.d[keys[-1]][0]) if keys else None)
        check_tree(tree)
    assert [k for k, _ in tree.items()] == sorted(ref.d)


@pytest.mark.parametrize("backend", ["avl", "btree"])
def test_sorted_inserts_stay_logarithmic(backend):
    tree = make_tree(backend)
    n = 20_000
    for i in range(n):
        tree.insert(i, None, 1)
    limit = 1.45 * n.bit_length() if backend == "avl" else 5
    assert tree.height() <= limit
    for i in range(0, n, 2):
        tree.delete(i)
    check_tree(tree)
    assert len(tree) == n // 2 and tree.total_weight() == n // 2


def test_unbalanced_bst_degenerates():
    tree = make_tree("bst")
    for i in range(500):
        tree.insert(i, None, 1)
    assert tree.height() == 500
