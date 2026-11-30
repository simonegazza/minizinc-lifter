import json, argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.colors import LinearSegmentedColormap

# ==========================
# GRAPH CONFIGURATION
# ==========================

# Perturbation rates (keys of run.json), each with its legend label and marker.
# The colour grows with the rate along COLORMAP, from blue (smallest rate) to
# bright red (largest rate). All the rates share the same marker, so that they
# are told apart by colour only.
DIFFS = [
    ("1", r"$k=1\%$", "o"),
    ("2", r"$k=2\%$", "o"),
    ("5", r"$k=5\%$", "o"),
    ("10", r"$k=10\%$", "o"),
    ("20", r"$k=20\%$", "o"),
    ("50", r"$k=50\%$", "o"),
]

# Increasing colormap of the perturbation rates: blue, purple, amber, bright
# red. Amber (Okabe-Ito) adds a light colour in the middle, which keeps the
# central rates apart from the extremes also under colour blindness, where
# they differ in lightness. The rates are spaced evenly along it, by position
# rather than by value.
COLORMAP = LinearSegmentedColormap.from_list(
    "perturbation", ["#0B3C9E", "#8E2F9C", "#E69F00", "#FF1F1F"]
)

def diff_colours():
    n = len(DIFFS)
    return [COLORMAP(i / (n - 1)) for i in range(n)]

# Methods (data key: label):
# - 1by1: original model, one instance at a time
# - assumptions: lifted model, one instance at a time, without nogood reuse
# - chain: lifted model, the whole chain reusing the nogoods (IINGL)
LABELS = {"1by1": "Ind.", "assumptions": "No Reuse", "chain": "IINGL"}

# One figure per comparison: (method on the x axis, method on the y axis, file
# name). Points above the diagonal are instances where the x method is faster.
COMPARISONS = [
    ("chain", "1by1", "scatter_ind_vs_iingl"),
    ("chain", "assumptions", "scatter_noreuse_vs_iingl"),
]

# Order of the problems in the figure; problems not listed here follow
PROBLEM_ORDER = ["colouring", "knapsack", "mosp", "radiation", "FREEDA"]

# Instance metrics that can be plotted on both axes: (axis label, suffix of the
# output file name, legend label of the shaded half, after the x method name)
METRICS = {
    "solveTime": ("solving time (s)", "", "faster"),
    "failures": ("failures", "_failures", "fewer failures"),
}

# Grid of the panels and size of the figure in inches: the whole text width of
# the IJCAI template is 7 in
COLUMNS = 3
FIGSIZE = (7.0, 4.9)

plt.rcParams.update({
    "font.family": "serif",
    "font.serif": ["Times New Roman", "Times", "STIXGeneral", "DejaVu Serif"],
    "mathtext.fontset": "stix",
    "font.size": 8,
    "axes.titlesize": 9,
    "axes.labelsize": 8,
    "legend.fontsize": 8,
    "xtick.labelsize": 7,
    "ytick.labelsize": 7,
})

def is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)

# Instances of each method in run.json (see compute_metrics.py)
def instances(experiment, method):
    if method == "chain":
        return experiment["chain.txt"]["chain"]
    if method == "1by1":
        return experiment["one-by-one.txt"]
    return experiment.get("assumptions.txt", [])

def pairs(repetitions, diff, x_method, y_method, metric):
    """(x, y) values of the instances of every chain of a perturbation rate,
    paired by position; instances missing either value are skipped."""
    result = []
    for repetition in repetitions:
        experiment = repetition[diff]
        for a, b in zip(instances(experiment, x_method),
                        instances(experiment, y_method)):
            x, y = a.get(metric), b.get(metric)
            if is_number(x) and is_number(y) and x > 0 and y > 0:
                result.append((x, y))
    return result

def ordered(problems):
    known = [p for p in PROBLEM_ORDER if p in problems]
    return known + [p for p in problems if p not in known]

def panel(ax, repetitions, problem, x_method, y_method, metric):
    values = []
    for (diff, _, marker), colour in zip(DIFFS, diff_colours()):
        pts = pairs(repetitions, diff, x_method, y_method, metric)
        if not pts:
            continue
        xs, ys = zip(*pts)
        values.extend(xs + ys)
        # Many overlapping points: translucent and without edge, so that dense
        # regions show up as darker areas
        ax.scatter(xs, ys, marker=marker, s=7, facecolor=colour,
                   edgecolor="none", alpha=0.45, zorder=3)

    # Square log-log axes covering all the points, with the parity line; the
    # shaded half is where the x method (IINGL) is faster
    low, high = min(values) / 2, max(values) * 2
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlim(low, high)
    ax.set_ylim(low, high)
    ax.set_aspect("equal")
    ax.plot([low, high], [low, high], color="grey", linewidth=0.7, zorder=2)
    ax.fill_between([low, high], [low, high], [high, high],
                    color="0.93", zorder=1)
    ax.grid(True, which="major", linewidth=0.3, color="0.85", zorder=0)
    ax.set_title(problem)
    label = METRICS[metric][0]
    ax.set_xlabel(f"{LABELS[x_method]} {label}")
    ax.set_ylabel(f"{LABELS[y_method]} {label}")

def generate_graph(data, x_method, y_method, metric):
    problems = ordered(list(data))
    rows = -(-len(problems) // COLUMNS)
    fig, axes = plt.subplots(rows, COLUMNS, figsize=FIGSIZE)
    axes = axes.flatten()

    for ax, problem in zip(axes, problems):
        panel(ax, data[problem], problem, x_method, y_method, metric)

    # The legend takes the first free cell, the other free cells are hidden
    free = axes[len(problems):]
    for ax in free:
        ax.axis("off")
    shaded = METRICS[metric][2]
    handles = [
        Line2D([], [], linestyle="", marker=marker, markersize=6,
               markerfacecolor=colour, markeredgecolor="none", label=label)
        for (_, label, marker), colour in zip(DIFFS, diff_colours())
    ]
    # The shaded half of each panel is the triangle above the diagonal, so its
    # legend entry is an upper-left right triangle
    handles.append(Line2D([], [], linestyle="",
                          marker=[(-1, -1), (-1, 1), (1, 1), (-1, -1)], markersize=10,
                          markerfacecolor="0.93", markeredgecolor="0.7",
                          label=f"{LABELS[x_method]} {shaded}"))
    legend_ax = free[0] if len(free) else axes[-1]
    legend_ax.legend(handles=handles, loc="center", frameon=False,
                     title="Perturbation rate", handletextpad=0.3)

    fig.tight_layout(pad=0.3, w_pad=0.8, h_pad=0.8)
    return fig

if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Generate, for each comparison of COMPARISONS, a figure "
        "with one log-log scatter plot of a per-instance metric for "
        "each problem, the perturbation rates told apart by colour and marker."
    )
    parser.add_argument("input", help="Per-instance results JSON (run.json)")
    parser.add_argument(
        "-o",
        "--output",
        default="tables",
        help="Output directory"
    )
    parser.add_argument(
        "-m",
        "--metric",
        choices=list(METRICS),
        default="solveTime",
        help="Per-instance metric on both axes"
    )
    args = parser.parse_args()

    with open(args.input) as f:
        data = json.load(f)

    output_dir = Path(args.output)
    output_dir.mkdir(parents=True, exist_ok=True)

    for x_method, y_method, name in COMPARISONS:
        fig = generate_graph(data, x_method, y_method, args.metric)
        suffix = METRICS[args.metric][1]
        fig.savefig(output_dir / f"{name}{suffix}.png", dpi=300)
        plt.close(fig)
