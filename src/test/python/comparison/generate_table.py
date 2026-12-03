#!/usr/bin/env python3
import sys
from pathlib import Path

from process_all import main as process

# Metrics to include for each method (JSON key -> LaTeX column title)
METHOD_COLUMNS = {
    "soft": [
        #("flatTimeMean", "Flat Time"),
        ("solveTimeMean", "Solve Time"),
        ("failures", "Failures"),
        #("cpPropagatorCalls", "CP Calls"),
    ],
    "lifted": [
        #("gMean(iterationSumFlatTime)", "Flat Time"),
        ("gMean(iterationSumSolveTime)", "Solve Time"),
        ("failures", "Failures"),
        #("cpPropagatorCalls", "CP Calls"),
    ],
}

# Final statuses of each method, with their column titles, in the order of the
# table: only the statuses of at least one instance are shown
STATUSES = [
    ("OPTIMAL_SOLUTION", "OPT"),
    ("SATISFIABLE", "SAT"),
    ("UNKNOWN", "UNK"),
    ("UNSATISFIABLE", "UNSAT"),
]


def global_timeouts(problem, pdata):
    """
    Instances for which the global budget of the lifted procedure expired,
    i.e. whose last solver call ended with UNSATISFIABLE while removing cores
    (independently of the status of CMPCS on the same instance).
    """
    return pdata["lifted"]["allStatusCounts"].get("UNSATISFIABLE", 0)


# Statuses not shown among the statuses of the table: the instances without a
# repair (UNKNOWN, and UNSATISFIABLE for Lifted, i.e. its global budget expired)
# are described in the caption
EXCLUDED_STATUSES = {"UNKNOWN", "UNSATISFIABLE"}


def collect_statuses(results):
    """Statuses (and titles) of at least one instance, for any method."""
    present = set()
    for pdata in results.values():
        for method in ("soft", "lifted"):
            present |= {s for s, n in pdata[method]["statusCounts"].items() if n > 0}
    present -= EXCLUDED_STATUSES
    known = [s for s, _ in STATUSES]
    return [(s, t) for s, t in STATUSES if s in present] + [(s, s) for s in sorted(present) if s not in known]


# Names of the problems in the table
PROBLEM_NAMES = {"latin": "Latin"}

# Columns of the table, after Problem and Method: (title, alignment, value of
# a method's metrics). Every numeric column has a single precision, and numbers
# and their headers are right-aligned, as the IJCAI guidelines ask.
def table_columns(statuses):
    return [
        ("Runtime", lambda m, method: f"{m[METHOD_COLUMNS[method][0][0]]:.2f}"),
        ("Failures", lambda m, method: f"{m['failures']:.2f}"),
    ] + [
        (title, lambda m, method, s=status: str(m["statusCounts"].get(s, 0)))
        for status, title in statuses
    ] + [
        ("Score", lambda m, method: f"{m['points']:.2f}"),
    ]


def problem_list(names):
    """Names joined as in English: "A", "A and B", "A, B, and C"."""
    if len(names) <= 2:
        return " and ".join(names)
    return ", ".join(names[:-1]) + ", and " + names[-1]


def timeout_sentence(results):
    """Where the instances of Lifted without a repair stopped: on the global
    budget (while removing cores) or on the per-call limit."""
    names = lambda key: [
        PROBLEM_NAMES.get(problem, problem)
        for problem, pdata in results.items()
        if (global_timeouts(problem, pdata) if key == "global"
            else pdata["lifted"]["unknowns"]) > 0
    ]
    parts = []
    if names("global"):
        parts.append(f"on the global budget on {problem_list(names('global'))}")
    if names("call"):
        parts.append(f"on the per-call limit on {problem_list(names('call'))}")
    return "for Lifted " + " and ".join(parts) if parts else ""


def generate_table(results):
    statuses = collect_statuses(results)
    columns = table_columns(statuses)
    method_names = {"soft": "CMPCS", "lifted": "Lifted"}

    lines = [
        r"\begin{table}[t]",
        r"\centering",
        r"\small",
        r"\setlength{\tabcolsep}{4pt}",
        rf"\begin{{tabular}}{{ll{'r' * len(columns)}}}",
        r"\toprule",
        " & ".join(["Problem", "Method"] + [title for title, _ in columns]) + r" \\",
    ]

    totals = {"soft": 0, "lifted": 0}
    for problem, pdata in results.items():
        lines.append(r"\midrule")
        for method in ("soft", "lifted"):
            metrics = pdata[method]
            name = PROBLEM_NAMES.get(problem, problem)
            row = [
                rf"\multirow{{2}}{{*}}{{{name}}}" if method == "soft" else "",
                method_names[method],
            ]
            row += [value(metrics, method) for _, value in columns]
            totals[method] += metrics["points"]
            lines.append(" & ".join(row) + r" \\")

    lines += [r"\bottomrule", r"\end{tabular}"]

    timeouts = timeout_sentence(results)
    table = "\n".join(lines)
    table += (
        "\n\\caption{Comparison with CMPCS (50 instances per problem). "
        r"\emph{Runtime} (s), \emph{Failures}: geometric means, summed over all calls "
        r"for Lifted; \emph{OPT}/\emph{SAT}: repair proven optimal (for Lifted, "
        r"over revoked parameters) or not; the remaining instances timed out"
        + (f", {timeouts}" if timeouts else "") + "; "
        r"\emph{Score}: per instance, one point to the stronger status, halved "
        r"between non-optimal repairs and split by time between optimal ones, as "
        r"in the MiniZinc Challenge rules~\cite{challenge}. "
        f"The total score is {totals['lifted']:.2f} for Lifted and "
        f"{totals['soft']:.2f} for CMPCS.}}\n"
        "\\label{tab:comparison}\n"
        "\\end{table}"
    )

    return table

def generate_flat_status_table(results):
    """
    Table with the flattening time of each method (minimum, geometric mean and
    maximum over the instances; for Lifted, summed over the iterations of each
    instance) and the fraction of the overall time spent in flattening.
    """
    method_names = {"soft": "CMPCS", "lifted": "Lifted"}

    lines = [
        r"\begin{table*}[t]",
        r"\centering",
        r"\begin{tabular}{c|c|ccc|c}",
        r"\multirow{2}{*}{Problem} & \multirow{2}{*}{Method} & \multicolumn{3}{c|}{Flat Time} & \multirow{2}{*}{Flat Share}\\",
        r"& & Min & Mean & Max & \\",
        r"\hline",
    ]
    problems = list(results)
    for problem, pdata in results.items():
        for method in ("soft", "lifted"):
            flat = pdata[method]["flatTime"]
            row = [
                rf"\multirow{{2}}{{*}}{{{problem}}}" if method == "soft" else "",
                method_names[method],
                f"{flat['min']:.2f}", f"{flat['mean']:.2f}", f"{flat['max']:.2f}",
                f"{100 * pdata[method]['flatShare']:.1f}\\%",
            ]
            lines.append(" & ".join(row) + r"\\")
        if problem != problems[-1]:
            lines.append(r"\hline")
    lines += [
        r"\end{tabular}",
        r"\caption{Flattening times of the comparison with CMPCS (\Cref{tab:comparison}) over the 50",
        r"instances of each benchmark. \emph{Flat Time} is the flattening time of each",
        r"instance, summed over its iterations for Lifted, aggregated over the instances",
        r"by minimum, geometric mean, and maximum; \emph{Flat Share} is the fraction of",
        r"the overall time (flattening and search), summed over the instances, spent in",
        r"flattening.}",
        r"\label{tab:comparison-flat}",
        r"\end{table*}",
    ]
    return "\n".join(lines)


def main(folder):
    results = process(folder)
    return generate_table(results), generate_flat_status_table(results)

if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(
        description="Generate a LaTeX table from benchmark results."
    )
    parser.add_argument(
        "folder",
        type=Path,
        help="Folder containing the benchmark results."
    )
    parser.add_argument(
        "-o", "--output",
        metavar="DIR",
        help="Write the generated LaTeX table into DIR."
    )
    args = parser.parse_args()

    table, flat_status_table = main(args.folder)

    if args.output is None:
        print(table)
        print()
        print(flat_status_table)
    else:
        folder = Path(args.output)
        location = folder / "table.tex"
        with open(location, "w") as f:
            f.write(table)
        flat_status = folder / "flat_status_table.tex"
        with open(flat_status, "w") as f:
            f.write(flat_status_table)
        print(f"Flattening times written to {flat_status}", file=sys.stderr)
