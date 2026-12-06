"""Generate publication-style diagrams and evaluation plots for the IEEE paper."""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch


ROOT = Path(__file__).resolve().parents[1]
FIG_DIR = ROOT / "docs" / "figures"
NAVY = "#17324D"
BLUE = "#3C78A8"
TEAL = "#4BAA9B"
GOLD = "#E5A94D"
INK = "#263746"
MUTED = "#607386"
PALE = "#F2F6F8"
WHITE = "#FFFFFF"


def _style() -> None:
    plt.rcParams.update({
        "font.family": "DejaVu Sans",
        "font.size": 8,
        "axes.titlesize": 9,
        "axes.labelsize": 8,
        "xtick.labelsize": 7,
        "ytick.labelsize": 7,
        "pdf.fonttype": 42,
        "ps.fonttype": 42,
    })


def _box(ax, xy, wh, title, detail, color=BLUE, title_size=8.2, detail_size=6.7):
    x, y = xy
    w, h = wh
    patch = FancyBboxPatch(
        (x, y), w, h,
        boxstyle="round,pad=0.025,rounding_size=0.08",
        facecolor=PALE, edgecolor=color, linewidth=1.15,
    )
    ax.add_patch(patch)
    ax.text(x + w / 2, y + h * 0.67, title, ha="center", va="center",
            color=NAVY, fontsize=title_size, fontweight="bold")
    ax.text(x + w / 2, y + h * 0.34, detail, ha="center", va="center",
            color=INK, fontsize=detail_size, linespacing=1.18)


def workflow() -> None:
    fig, ax = plt.subplots(figsize=(7.1, 1.55))
    ax.set_xlim(0, 7.1)
    ax.set_ylim(0, 1.55)
    ax.axis("off")
    steps = [
        ("1  Profile", "PDF CV\nextract + edit", BLUE),
        ("2  Targets", "country, school,\ndegree, intake", BLUE),
        ("3  Discover", "agent + hybrid\nranking", TEAL),
        ("4  Evidence", "cited fit\nexplanation", TEAL),
        ("5  Draft", "RAG + claim\nverification", GOLD),
        ("6  Outreach", "approve draft,\ntrack reply", GOLD),
    ]
    x0, width, gap, y, height = 0.05, 1.04, 0.15, 0.35, 0.82
    for i, (title, detail, color) in enumerate(steps):
        x = x0 + i * (width + gap)
        _box(ax, (x, y), (width, height), title, detail, color, 7.5, 6.2)
        if i < len(steps) - 1:
            ax.annotate("", xy=(x + width + gap - 0.025, y + height / 2),
                        xytext=(x + width + 0.025, y + height / 2),
                        arrowprops={"arrowstyle": "->", "lw": 1.1, "color": MUTED})
    ax.text(3.55, 1.43, "END-TO-END STUDENT WORKFLOW", ha="center",
            va="center", color=NAVY, fontsize=8.5, fontweight="bold")
    ax.text(5.55, 0.13, "Human approval before external action",
            ha="center", va="center", color=MUTED, fontsize=6.5, style="italic")
    fig.savefig(FIG_DIR / "workflow.pdf", bbox_inches="tight", pad_inches=0.03)
    plt.close(fig)


def architecture() -> None:
    fig, ax = plt.subplots(figsize=(7.1, 2.35))
    ax.set_xlim(0, 7.1)
    ax.set_ylim(0, 2.35)
    ax.axis("off")
    _box(ax, (0.08, 1.30), (1.22, 0.68), "Student", "CV, targets,\nreview + approval", BLUE)
    _box(ax, (1.62, 1.30), (1.45, 0.68), "Next.js Web", "OAuth UI + API\nproxy", BLUE)
    _box(ax, (3.40, 1.30), (1.55, 0.68), "FastAPI", "F1-F8 routes,\npolicy + workflow", TEAL)
    _box(ax, (5.30, 1.30), (1.68, 0.68), "AI Services", "retrieval, LLM,\nclaim verifier", GOLD)
    for x1, x2 in ((1.30, 1.62), (3.07, 3.40), (4.95, 5.30)):
        ax.annotate("", xy=(x2 - 0.03, 1.64), xytext=(x1 + 0.03, 1.64),
                    arrowprops={"arrowstyle": "->", "lw": 1.2, "color": MUTED})

    _box(ax, (1.12, 0.20), (1.72, 0.63), "SQLite", "profiles, drafts,\nevents, outreach", TEAL)
    _box(ax, (3.12, 0.20), (1.72, 0.63), "OpenAlex Corpus", "frozen professors,\npapers, seeds", TEAL)
    _box(ax, (5.13, 0.20), (1.82, 0.63), "Google APIs", "Gmail draft/read;\nCalendar create", GOLD)
    ax.annotate("", xy=(2.25, 0.87), xytext=(4.00, 1.27),
                arrowprops={"arrowstyle": "<->", "lw": 1.0, "color": MUTED})
    ax.annotate("", xy=(3.95, 0.87), xytext=(5.65, 1.27),
                arrowprops={"arrowstyle": "<->", "lw": 1.0, "color": MUTED})
    ax.annotate("", xy=(6.02, 0.87), xytext=(6.10, 1.27),
                arrowprops={"arrowstyle": "<->", "lw": 1.0, "color": MUTED})
    ax.text(3.55, 2.20, "SYSTEM ARCHITECTURE", ha="center", va="center",
            color=NAVY, fontsize=9, fontweight="bold")
    ax.text(3.55, 0.02, "AI outputs are checked; user approval gates Gmail and status changes",
            ha="center", va="center", color=MUTED, fontsize=6.4, style="italic")
    fig.savefig(FIG_DIR / "architecture.pdf", bbox_inches="tight", pad_inches=0.03)
    plt.close(fig)


def evaluation() -> None:
    fig, (left, right) = plt.subplots(1, 2, figsize=(7.1, 2.35))
    fig.subplots_adjust(left=0.075, right=0.99, top=0.84, bottom=0.24, wspace=0.35)

    methods = ["BM25", "Hybrid", "Hybrid +\nrerank"]
    ndcg = [0.9382, 0.9406, 0.9228]
    latency = [0.25, 230, 3740]
    bars = left.bar(methods, ndcg, color=[BLUE, TEAL, GOLD], width=0.62)
    left.set_ylim(0.90, 0.95)
    left.set_ylabel("nDCG@10 (axis starts at 0.90)")
    left.set_title("Retrieval quality", color=NAVY, fontweight="bold")
    left.grid(axis="y", alpha=0.22, linewidth=0.6)
    left.set_axisbelow(True)
    for bar, value in zip(bars, ndcg):
        left.text(bar.get_x() + bar.get_width() / 2, value + 0.001,
                  f"{value:.3f}", ha="center", va="bottom", fontsize=6.6, color=INK)
    left2 = left.twinx()
    left2.plot(methods, latency, color=NAVY, marker="o", linewidth=1.5, markersize=4)
    left2.set_yscale("log")
    left2.set_ylim(0.1, 10000)
    left2.set_ylabel("Median latency (ms, log scale)", color=NAVY)
    left2.tick_params(axis="y", colors=NAVY)
    for x, val in enumerate(latency):
        left2.annotate(f"{val:g} ms", (x, val), xytext=(0, 7),
                       textcoords="offset points", ha="center", fontsize=6.1, color=NAVY)

    classifiers = ["Lexical", "TF-IDF + LR", "LoRA"]
    accuracy = [0.9733, 0.9600, 0.2000]
    macro_f1 = [0.9732, 0.9588, 0.0667]
    x = range(len(classifiers))
    width = 0.34
    b1 = right.bar([i - width / 2 for i in x], accuracy, width, label="Accuracy", color=BLUE)
    b2 = right.bar([i + width / 2 for i in x], macro_f1, width, label="Macro-F1", color=TEAL)
    right.set_ylim(0, 1.12)
    right.set_ylabel("Score")
    right.set_xticks(list(x), classifiers)
    right.set_title("Reply classification", color=NAVY, fontweight="bold")
    right.grid(axis="y", alpha=0.22, linewidth=0.6)
    right.set_axisbelow(True)
    right.legend(frameon=False, loc="upper right", fontsize=6.5)
    for group in (b1, b2):
        for bar in group:
            right.text(bar.get_x() + bar.get_width() / 2, bar.get_height() + 0.02,
                       f"{bar.get_height():.2f}", ha="center", va="bottom",
                       fontsize=6.2, color=INK)
    fig.suptitle("REPORTED EVALUATION COMPARISONS", color=NAVY,
                 fontsize=9, fontweight="bold")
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
