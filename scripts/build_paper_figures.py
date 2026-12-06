"""Generate publication-style diagrams and evaluation plots for the IEEE paper."""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.patches import FancyArrowPatch, Rectangle


ROOT = Path(__file__).resolve().parents[1]
FIG_DIR = ROOT / "docs" / "figures"
BLACK = "#202020"
DARK = "#454545"
MID = "#777777"
LIGHT = "#F0F0F0"
WHITE = "#FFFFFF"


def _style() -> None:
    plt.rcParams.update({
        "font.family": "serif",
        "font.serif": ["Nimbus Roman"],
        "font.size": 8,
        "axes.titlesize": 8,
        "axes.labelsize": 7.5,
        "xtick.labelsize": 7,
        "ytick.labelsize": 7,
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
        "axes.edgecolor": BLACK,
        "text.color": BLACK,
        "axes.labelcolor": BLACK,
        "xtick.color": BLACK,
        "ytick.color": BLACK,
    })


def _box(ax, xy, wh, title, detail, fill=WHITE, title_size=8.2, detail_size=6.7):
    x, y = xy
    w, h = wh
    patch = Rectangle((x, y), w, h, facecolor=fill, edgecolor=DARK, linewidth=0.8)
    ax.add_patch(patch)
    ax.text(x + w / 2, y + h * 0.67, title, ha="center", va="center",
            color=BLACK, fontsize=title_size, fontweight="bold")
    ax.text(x + w / 2, y + h * 0.34, detail, ha="center", va="center",
            color=DARK, fontsize=detail_size, linespacing=1.18)


def _arrow(ax, start, end, *, color=DARK, lw=0.8, style="-"):
    ax.add_patch(FancyArrowPatch(
        start, end, arrowstyle="-|>", mutation_scale=7,
        linewidth=lw, linestyle=style, color=color,
        shrinkA=1.5, shrinkB=1.5,
    ))


def workflow() -> None:
    fig, ax = plt.subplots(figsize=(7.05, 1.45))
    ax.set_xlim(0, 7.05)
    ax.set_ylim(0, 1.45)
    ax.axis("off")
    steps = [
        ("Profile", "CV extraction\nand confirmation", WHITE),
        ("Targets", "country, institution,\ndegree, intake", WHITE),
        ("Discovery", "agentic search\nand ranking", LIGHT),
        ("Evidence", "retrieved papers\nand citations", LIGHT),
        ("Draft", "RAG generation\nand verification", LIGHT),
        ("Outreach", "human approval\nand reply tracking", WHITE),
    ]
    x0, width, gap, y, height = 0.06, 1.04, 0.14, 0.37, 0.72
    for i, (title, detail, fill) in enumerate(steps):
        x = x0 + i * (width + gap)
        _box(ax, (x, y), (width, height), title, detail, fill, 8, 6.5)
        if i < len(steps) - 1:
            _arrow(ax, (x + width + 0.015, y + height / 2),
                   (x + width + gap - 0.015, y + height / 2))
    ax.text(3.55, 0.16, "Shading indicates AI-assisted stages; decisions and external actions remain user-controlled.",
            ha="center", va="center", color=DARK, fontsize=7, style="italic")
    fig.savefig(FIG_DIR / "workflow.pdf", bbox_inches="tight", pad_inches=0.04)
    plt.close(fig)


def architecture() -> None:
    fig, ax = plt.subplots(figsize=(7.05, 2.0))
    ax.set_xlim(0, 7.05)
    ax.set_ylim(0, 2.0)
    ax.axis("off")
    boxes = [
        (0.05, 1.20, 1.34, "Student", "CV, targets,\nreview and approval", WHITE),
        (1.82, 1.20, 1.34, "Next.js", "OAuth interface\nand API proxy", WHITE),
        (3.59, 1.20, 1.42, "FastAPI", "F1-F8 workflow\nand policy", WHITE),
        (5.42, 1.20, 1.56, "AI components", "retrieval, generation,\nclaim verification", LIGHT),
    ]
    for x, y, w, title, detail, fill in boxes:
        _box(ax, (x, y), (w, 0.58), title, detail, fill, 8, 6.5)
    for x1, x2 in ((1.39, 1.82), (3.16, 3.59), (5.01, 5.42)):
        _arrow(ax, (x1 + 0.02, 1.49), (x2 - 0.02, 1.49))

    stores = [
        (1.00, 0.20, 1.53, "SQLite", "profile and workflow state"),
        (3.01, 0.20, 1.53, "Research corpus", "professors, papers, seeds"),
        (5.02, 0.20, 1.53, "Google APIs", "Gmail drafts; Calendar events"),
    ]
    for x, y, w, title, detail in stores:
        _box(ax, (x, y), (w, 0.55), title, detail, WHITE, 8, 6.3)
    _arrow(ax, (4.20, 1.18), (1.76, 0.78), color=MID, style="--")
    _arrow(ax, (5.93, 1.18), (3.78, 0.78), color=MID, style="--")
    _arrow(ax, (4.90, 1.18), (5.80, 0.78), color=MID, style="--")
    ax.text(0.08, 0.04, "Solid: request flow     Dashed: data access",
            ha="left", va="center", color=DARK, fontsize=6.8, style="italic")
    fig.savefig(FIG_DIR / "architecture.pdf", bbox_inches="tight", pad_inches=0.04)
    plt.close(fig)


def evaluation() -> None:
    fig, axes = plt.subplots(1, 3, figsize=(7.05, 2.0))
    fig.subplots_adjust(left=0.065, right=0.99, top=0.92, bottom=0.28, wspace=0.54)
    for ax in axes:
        ax.spines["top"].set_visible(False)
        ax.spines["right"].set_visible(False)
        ax.spines["left"].set_linewidth(0.55)
        ax.spines["bottom"].set_linewidth(0.55)
        ax.tick_params(width=0.5, length=2)
        ax.grid(axis="y", color="#D8D8D8", linewidth=0.45, zorder=0)
        ax.set_axisbelow(True)

    methods = ["BM25", "Hybrid", "Hybrid +\nrerank"]
    ndcg = [0.9382, 0.9406, 0.9228]
    bars = axes[0].bar(methods, ndcg, color=["#B8B8B8", "#666666", "#E0E0E0"],
                       edgecolor=BLACK, linewidth=0.5, width=0.62, zorder=3)
    axes[0].set_ylim(0, 1.08)
    axes[0].set_ylabel("nDCG@10")
    axes[0].set_title("(a) Retrieval quality", pad=5, fontweight="bold")
    axes[0].tick_params(axis="x", labelsize=6.4)
    for bar, value in zip(bars, ndcg):
        axes[0].text(bar.get_x() + bar.get_width() / 2, value + 0.018,
                     f"{value:.3f}", ha="center", va="bottom", fontsize=6.5)

    latency = [0.25, 230, 3740]
    axes[1].bar(methods, latency, color=["#B8B8B8", "#666666", "#E0E0E0"],
                edgecolor=BLACK, linewidth=0.5, width=0.62, zorder=3)
    axes[1].set_yscale("log")
    axes[1].set_ylim(0.1, 10000)
    axes[1].set_ylabel("Median latency (ms, log scale)")
    axes[1].set_title("(b) Retrieval latency", pad=5, fontweight="bold")
    axes[1].tick_params(axis="x", labelsize=6.4)
    for x, value in enumerate(latency):
        axes[1].text(x, value * 1.6, f"{value:g}", ha="center", va="bottom", fontsize=6.5)

    classifiers = ["Lexical", "TF-IDF\n+ LR", "LoRA"]
    accuracy = [0.9733, 0.9600, 0.2000]
    macro_f1 = [0.9732, 0.9588, 0.0667]
    x = range(len(classifiers))
    width = 0.34
    b1 = axes[2].bar([i - width / 2 for i in x], accuracy, width,
                     label="Accuracy", color="#777777", edgecolor=BLACK, linewidth=0.45, zorder=3)
    b2 = axes[2].bar([i + width / 2 for i in x], macro_f1, width,
                     label="Macro-F1", color="#D0D0D0", edgecolor=BLACK, linewidth=0.45, zorder=3)
    axes[2].set_ylim(0, 1.12)
    axes[2].set_ylabel("Score")
    axes[2].set_xticks(list(x), classifiers)
    axes[2].set_title("(c) Reply classification", pad=5, fontweight="bold")
    axes[2].tick_params(axis="x", labelsize=6.5)
    axes[2].legend(frameon=False, loc="upper right", fontsize=6.1, handlelength=1.1)
    for group in (b1, b2):
        for bar in group:
            axes[2].text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.025,
                         f"{bar.get_height():.2f}", ha="center", va="bottom", fontsize=6.1)
    fig.savefig(FIG_DIR / "evaluation.pdf", bbox_inches="tight", pad_inches=0.04)
    plt.close(fig)


def main() -> None:
    FIG_DIR.mkdir(parents=True, exist_ok=True)
    _style()
    workflow()
    architecture()
    evaluation()
    print(f"Wrote figures to {FIG_DIR}")


if __name__ == "__main__":
    main()
