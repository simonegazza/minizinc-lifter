import json, argparse, random, math
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.ticker import FixedLocator, FuncFormatter, LogLocator, NullFormatter

# ==========================
# GRAPH CONFIGURATION
# ==========================

# Perturbation rates (keys of run.json), each with its legend label and marker.
# The colour grows with the rate along COLORMAP, from blue (smallest rate) to
# bright red (largest rate); the marker keeps the rates apart when the figure
# is printed in black and white, as required by the IJCAI guidelines.
DIFFS = [
    ("1", r"$\rho=1\%$", "o"),
    ("2", r"$\rho=2\%$", "s"),
    ("5", r"$\rho=5\%$", "^"),
    ("10", r"$\rho=10\%$", "D"),
    ("20", r"$\rho=20\%$", "v"),
    ("50", r"$\rho=50\%$", "P"),
]

# Increasing colormap of the perturbation rates: blue, purple, amber, bright
# red. Amber (Okabe-Ito) adds a light colour in the middle, which keeps the
# central rates apart from the extremes also under colour blindness, where
# they differ in lightness. The rates are spaced evenly along it, by position
# rather than by value.
COLORMAP = LinearSegmentedColormap.from_list(
    "perturbation", ["#0B3C9E", "#8E2F9C", "#E69F00", "#FF1F1F"]
)

# Order of the problems in the figure; problems not listed here follow
PROBLEM_ORDER = ["colouring", "knapsack", "mosp", "radiation", "FREEDA"]

# One figure per metric, comparing IINGL (x axis) with the original model
# solved one instance at a time (y axis), on two rows of square panels:
#
#   by rate:     [rho=1%] [rho=2%] ... [rho=50%] [legend: problems]
#   by problem:  [colouring] ... [FREEDA] [legend: rates]
#
# In the first row each panel holds the instances of one perturbation rate,
# coloured by problem; in the second row each panel holds the instances of one
# problem, coloured by rate. All the panels of a figure show the same metric,
# so they share both axes: tick labels are drawn only on the left column and
# below the lowest panel of each column. Axes have no labels: what they show
# is left to the caption, so that every text can stay at TEXT_SIZE.
X_METHOD, Y_METHOD = "chain", "1by1"

# Metrics, each with the suffix of its output file
METRICS = {
    "solveTime": "time",
    "failures": "failures",
}

# Layout in inches. The width is the text width of the IJCAI template, so that
# the figure is included at its natural size (width=\textwidth) and its texts
# are printed at TEXT_SIZE points. The panels are placed by hand, since an
# automatic layout leaves large gaps around equal-aspect panels.
WIDTH = 7.0
TEXT_SIZE = 9
COLUMNS = len(DIFFS) + 1   # one panel per rate, plus the legend
LEFT = 0.36                # tick labels of the y axis
RIGHT = 0.02
COLUMN_GAP = 0.05
TITLE = 0.17               # panel titles
TICKS = 0.17               # tick labels of the x axis
ROW_GAP = 0.04
TOP = 0.02
BOTTOM = 0.02
PANEL = (WIDTH - LEFT - RIGHT - (COLUMNS - 1) * COLUMN_GAP) / COLUMNS
HEIGHT = TOP + 2 * (TITLE + PANEL + TICKS) + ROW_GAP + BOTTOM

# Labels of the perturbation rates, called rho in the paper
RATE_LABELS = [rf"$\rho={diff}\%$" for diff, _, _ in DIFFS]

# Categorical colours of the problems, from the Okabe-Ito palette
# (distinguishable under the common forms of colour blindness), and their
# markers, which keep the problems apart when the figure is printed in black
# and white (the rates use the markers of DIFFS)
PROBLEM_COLOURS = ["#0072B2", "#E69F00", "#009E73", "#D55E00", "#CC79A7"]
PROBLEM_MARKERS = ["o", "s", "^", "D", "v"]

# Many overlapping points: translucent and drawn in random order, so that no
# group systematically hides another one; large enough for their shape to be
# recognised in print
POINT_SIZE = 6
POINT_ALPHA = 0.2
SEED = 0

# Line widths in points: the IJCAI guidelines require 1/2 point or thicker
LINE = 0.5

plt.rcParams.update({
    "font.family": "serif",
    "font.serif": ["Times New Roman", "Times", "STIXGeneral", "DejaVu Serif"],
    "mathtext.fontset": "stix",
    "font.size": TEXT_SIZE,
    "axes.titlesize": TEXT_SIZE,
    "legend.fontsize": TEXT_SIZE,
    "xtick.labelsize": TEXT_SIZE,
    "ytick.labelsize": TEXT_SIZE,
})

def diff_colours():
    n = len(DIFFS)
    return [COLORMAP(i / (n - 1)) for i in range(n)]

def plain_tick(value, _):
    """Tick label without exponents (0.01, 1, 100, 10k, 1M), so that it is
    printed at the full font size."""
    for scale, suffix in ((1e6, "M"), (1e3, "k")):
        if value >= scale:
            return f"{value / scale:g}{suffix}"
    return f"{value:g}"

PLAIN_TICKS = FuncFormatter(plain_tick)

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

def points(data, metric):
    """(x, y, rate index, problem index) of every instance."""
    problems = ordered(list(data))
    result = []
    for p, problem in enumerate(problems):
        for r, (diff, _, _) in enumerate(DIFFS):
            for x, y in pairs(data[problem], diff, X_METHOD, Y_METHOD, metric):
                result.append((x, y, r, p))
    return problems, result

def problem_style(p):
    return (PROBLEM_COLOURS[p % len(PROBLEM_COLOURS)],
            PROBLEM_MARKERS[p % len(PROBLEM_MARKERS)])

def rate_styles():
    return [(colour, marker)
            for (_, _, marker), colour in zip(DIFFS, diff_colours())]

def draw(ax, pts, title):
    """Points as (x, y, colour, marker), drawn in the given order: a scatter
    call takes a single marker, so each run of points sharing their marker is
    drawn in its own call, which keeps the random order across groups."""
    run = []
    for point in pts + [None]:
        if run and (point is None or point[3] != run[0][3]):
            xs, ys, cs, _ = zip(*run)
            ax.scatter(xs, ys, s=POINT_SIZE, c=cs, marker=run[0][3],
                       edgecolor="none", alpha=POINT_ALPHA, zorder=3,
                       rasterized=True)
            run = []
        if point is not None:
            run.append(point)
    ax.set_title(title, pad=2)

def major_ticks(low, high):
    """Every other power of ten in [low, high], with the offset that keeps the
    ticks farthest from the edges: a tick label on the edge of a panel would
    touch the one of the next panel."""
    first, last = math.ceil(math.log10(low)), math.floor(math.log10(high))
    def edge_distance(ticks):
        return min(ticks[0] - math.log10(low), math.log10(high) - ticks[-1])
    options = [list(range(first + offset, last + 1, 2)) for offset in (0, 1)]
    best = max((t for t in options if t), key=edge_distance)
    return [10.0 ** t for t in best]

def style(ax, low, high):
    """Square log-log axes with the parity line: points above it are instances
    where IINGL is better (the original model takes longer or fails more).
    No shading, which the IJCAI guidelines ask to avoid ("screens")."""
    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlim(low, high)
    ax.set_ylim(low, high)
    ax.set_aspect("equal")
    ax.plot([low, high], [low, high], color="0.35", linewidth=LINE, zorder=2)
    # Few major ticks, away from the edges, so that their labels fit at
    # TEXT_SIZE without touching those of the next panel
    for axis in (ax.xaxis, ax.yaxis):
        axis.set_major_locator(FixedLocator(major_ticks(low, high)))
        axis.set_minor_locator(LogLocator(base=10, subs="auto", numticks=10))
        axis.set_major_formatter(PLAIN_TICKS)
        axis.set_minor_formatter(NullFormatter())
    ax.tick_params(which="major", length=2, pad=1, width=LINE)
    ax.tick_params(which="minor", length=1, width=LINE)
    for spine in ax.spines.values():
        spine.set_linewidth(LINE)
    ax.grid(True, which="major", linewidth=LINE, color="0.88", zorder=0)

def cell(fig, row, column):
    """Axes of the panel in the given row and column."""
    left = LEFT + column * (PANEL + COLUMN_GAP)
    top = HEIGHT - TOP - TITLE - row * (PANEL + TICKS + ROW_GAP + TITLE)
    return fig.add_axes([left / WIDTH, (top - PANEL) / HEIGHT,
                         PANEL / WIDTH, PANEL / HEIGHT])

def legend(ax, styles, labels):
    ax.axis("off")
    ax.legend(
        handles=[Line2D([], [], linestyle="", marker=m, markersize=4,
                        markerfacecolor=c, markeredgecolor="none", label=l)
                 for (c, m), l in zip(styles, labels)],
        loc="center", frameon=False, handlelength=0.8, handletextpad=0.3,
        borderaxespad=0.0, labelspacing=0.25)

def generate_graph(data, metric):
    problems, pts = points(data, metric)
    random.Random(SEED).shuffle(pts)
    rates = rate_styles()
    values = [v for x, y, _, _ in pts for v in (x, y)]
    low, high = min(values) / 2, max(values) * 2

    fig = plt.figure(figsize=(WIDTH, HEIGHT))
    panels = {}

    # First row: one panel per rate, coloured by problem
    for r, label in enumerate(RATE_LABELS):
        ax = cell(fig, 0, r)
        draw(ax, [(x, y, *problem_style(p)) for x, y, rr, p in pts if rr == r],
             label)
        panels[0, r] = ax
    legend(cell(fig, 0, len(RATE_LABELS)),
           [problem_style(p) for p in range(len(problems))], problems)

    # Second row: one panel per problem, coloured by rate
    for p, problem in enumerate(problems):
        ax = cell(fig, 1, p)
        draw(ax, [(x, y, *rates[r]) for x, y, r, pp in pts if pp == p],
             problem)
        panels[1, p] = ax
    legend(cell(fig, 1, len(problems)), rates, RATE_LABELS)

    # All the panels share both axes: tick labels only on the left column and
    # below the lowest panel of each column
    first = panels[0, 0]
    for (row, column), ax in panels.items():
        if ax is not first:
            ax.sharex(first)
            ax.sharey(first)
        style(ax, low, high)
        ax.tick_params(labelleft=column == 0,
                       labelbottom=(row + 1, column) not in panels)
    return fig

if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description="Generate, for solving times and failures, a figure "
        "comparing IINGL with the original model on every instance: one "
        "panel per perturbation rate coloured by problem, and one panel per "
        "problem coloured by rate."
    )
    parser.add_argument("input", help="Per-instance results JSON (run.json)")
    parser.add_argument(
        "-o",
        "--output",
        default="tables",
        help="Output directory"
    )
    args = parser.parse_args()

    with open(args.input) as f:
        data = json.load(f)

    output_dir = Path(args.output)
    output_dir.mkdir(parents=True, exist_ok=True)

    for metric, suffix in METRICS.items():
        fig = generate_graph(data, metric)
        fig.savefig(output_dir / f"summary_{suffix}.png", dpi=600)
        plt.close(fig)
