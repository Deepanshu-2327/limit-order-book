"""Draw figures/scaling.png and figures/mixed.png from results/bench.json."""
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
COLORS = {"avl": "#257de0", "btree": "#f47230", "bst": "#00b894"}
NAMES = {"avl": "AVL", "btree": "B-tree (t=16)", "bst": "Unbalanced BST"}
TEXT, MUTED, GRID = "#191919", "#666666", "#e6e6e6"


def style(ax):
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(MUTED)
    ax.tick_params(colors=MUTED, labelsize=9)
    ax.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def scaling(res):
    fig, axes = plt.subplots(1, 2, figsize=(10, 4), sharey=True)
    titles = {"queue": "All orders at one price (deep queue)",
              "ladder": "Every order at a new, higher price"}
    for ax, shape in zip(axes, ("queue", "ladder")):
        for b in ("bst", "avl", "btree"):
            rows = res["scaling"][shape][b]
            x = [r["n"] for r in rows]
            y = [r["add_us_per_order"] for r in rows]
            ax.plot(x, y, color=COLORS[b], linewidth=2, marker="o", markersize=5,
                    markeredgecolor="white", markeredgewidth=1.5)
            dy = {"avl": 1.25, "btree": 0.8, "bst": 1.0}[b]
            ax.annotate(NAMES[b], (x[-1], y[-1] * dy), xytext=(6, 0), textcoords="offset points",
                        va="center", fontsize=9, color=TEXT)
        ax.set_xscale("log")
        ax.set_yscale("log")
        ax.set_xlim(800, 4e5)
        ax.set_title(titles[shape], fontsize=10, color=TEXT, loc="left")
        ax.set_xlabel("orders in the book (N)", fontsize=9, color=MUTED)
        style(ax)
    axes[0].set_ylabel("µs per inserted order", fontsize=9, color=MUTED)
    fig.suptitle("Insert cost as the book grows (timestamps assigned by the engine, so always increasing)",
                 fontsize=11, color=TEXT, x=0.01, ha="left")
    fig.tight_layout()
    fig.savefig(ROOT / "figures" / "scaling.png", dpi=160)


def mixed(res):
    profiles = list(res["mixed"])
    backends = ["avl", "btree", "bst"]
    fig, ax = plt.subplots(figsize=(7, 3.6))
    width = 0.26
    for i, b in enumerate(backends):
        xs = [p + (i - 1) * (width + 0.02) for p in range(len(profiles))]
        vals = [res["mixed"][p][b]["ops_per_sec"] / 1000 for p in profiles]
        ax.bar(xs, vals, width=width, color=COLORS[b], label=NAMES[b])
        for x, v in zip(xs, vals):
            ax.text(x, v + 4, f"{v:.0f}k", ha="center", fontsize=8, color=TEXT)
    labels = {"balanced": "balanced book\n(~7k resting orders)", "deep": "deep book\n(~18k resting orders)"}
    ax.set_xticks(range(len(profiles)), [labels.get(p, p) for p in profiles])
    ax.set_ylabel("operations per second (thousands)", fontsize=9, color=MUTED)
    ax.set_title("Mixed workload, 300k operations", fontsize=11, color=TEXT, loc="left")
    ax.legend(frameon=False, fontsize=9, loc="upper right", labelcolor=TEXT)
    ax.set_ylim(0, max(res["mixed"][p][b]["ops_per_sec"] for p in profiles for b in backends) / 1000 * 1.25)
    style(ax)
    ax.grid(False, axis="x")
    fig.tight_layout()
    fig.savefig(ROOT / "figures" / "mixed.png", dpi=160)


if __name__ == "__main__":
    res = json.loads((ROOT / "results" / "bench.json").read_text())
    (ROOT / "figures").mkdir(exist_ok=True)
    scaling(res)
    mixed(res)
