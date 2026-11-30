#!/usr/bin/env python3
import os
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

# Timeouts multi-column: "Call" (instances whose last solver call ended with
# status Unknown) is given for each method, "Global" (instances for which the
# global budget of the lifted procedure expired) only for Lifted ("N/A" for
# CMPCS, which has no global budget)
TIMEOUTS = ("Timeouts", [("Call", "unknowns"), ("Global", "globalTO")])

# Final statuses of each method, with their column titles, in the order of the
# table: only the statuses of at least one instance are shown
STATUSES = [
    ("OPTIMAL_SOLUTION", "OPT"),
    ("SATISFIABLE", "SAT"),
    ("UNKNOWN", "UNK"),
    ("UNSATISFIABLE", "UNSAT"),
]
STATUS_TITLE = "Status"

def fmt(x):
    """Pretty formatting for numbers."""
    if isinstance(x, int):
        return str(x)
    if isinstance(x, float):
        # values up to 10^5 fit in the column without scientific notation
        if abs(x) >= 1e6:
            return f"{x:.2e}"
        if abs(x) >= 100:
            return f"{x:.2f}"
        if abs(x) >= 1:
            return f"{x:.4f}"
        return f"{x:.4f}"
    return str(x)


def global_timeouts(problem, pdata):
    """
    Instances for which the global budget of the lifted procedure expired,
    i.e. whose last solver call ended with UNSATISFIABLE while removing cores
    (independently of the status of CMPCS on the same instance).
    """
    return pdata["lifted"]["allStatusCounts"].get("UNSATISFIABLE", 0)


# Statuses not shown among the statuses of the table: UNKNOWN is already
# reported as call timeout (Timeouts > Call)
EXCLUDED_STATUSES = {"UNKNOWN"}


def collect_statuses(results):
    """Statuses (and titles) of at least one instance, for any method."""
    present = set()
    for pdata in results.values():
        for method in ("soft", "lifted"):
            present |= {s for s, n in pdata[method]["statusCounts"].items() if n > 0}
    present -= EXCLUDED_STATUSES
    known = [s for s, _ in STATUSES]
    return [(s, t) for s, t in STATUSES if s in present] + [(s, s) for s in sorted(present) if s not in known]


def generate_table(results):
    timeouts_title, timeouts_cols = TIMEOUTS
    statuses = collect_statuses(results)
    method_names = {"soft": "CMPCS", "lifted": "Lifted"}

    alignment = (
        "c|c|"
        + "|".join("r" for _ in METHOD_COLUMNS["soft"])
        + "|" + "r" * len(timeouts_cols)
        + "|" + "r" * len(statuses)
        + "|r"
    )

    lines = [
        r"\begin{table*}[t]",
        r"\centering",
        rf"\begin{{tabular}}{{{alignment}}}",
        r"\multirow{2}{*}{Problem} & "
        r"\multirow{2}{*}{Method} & "
        + " &\n".join(rf"\multirow{{2}}{{*}}{{{title}}}" for _, title in METHOD_COLUMNS["soft"])
        + " &\n" + rf"\multicolumn{{{len(timeouts_cols)}}}{{c|}}{{{timeouts_title}}}"
        + " &\n" + rf"\multicolumn{{{len(statuses)}}}{{c|}}{{{STATUS_TITLE}}}"
        + " &\n" + r"\multirow{2}{*}{Score} \\",
        " & " * (2 + len(METHOD_COLUMNS["soft"]))
        + " & ".join([title for title, _ in timeouts_cols] + [title for _, title in statuses])
        + r" & \\",
        r"\hline",
    ]

    totals = {"soft": 0, "lifted": 0}
    for problem, pdata in results.items():
        for method in ("soft", "lifted"):
            metrics = pdata[method]
            row = [
                rf"\multirow{{2}}{{*}}{{{problem}}}" if method == "soft" else "",
                method_names[method],
            ]
            row += [fmt(metrics[key]) for key, _ in METHOD_COLUMNS[method]]
            row.append(fmt(metrics["unknowns"]))
            # The global budget exists only for Lifted
            row.append("N/A" if method == "soft" else str(global_timeouts(problem, pdata)))
            row += [str(metrics["statusCounts"].get(status, 0)) for status, _ in statuses]
            row.append(f"{metrics['points']:.2f}")
            totals[method] += metrics["points"]
            lines.append(" & ".join(row) + r" \\")
        if problem != list(results)[-1]:
            lines.append(r"\hline")

    lines.append(r"\end{tabular}")

    # Points over all the problems (sum of the rows) in the caption
    table = "\n".join(lines)
    table += (
        "\n\\caption{Comparison with CMPCS (50 instances per problem). "
        r"\emph{Solve Time} (s), \emph{Failures}: geometric means, summed over all "
        r"calls for Lifted; \emph{Call}: last call ended without answer; "
        r"\emph{Global}: Lifted exhausted its budget before completing core "
        r"enumeration; \emph{OPT}/\emph{SAT}: repair proven optimal (for Lifted, "
        r"over the revoked parameters) or not; \emph{Score}: per instance, one point "
        r"to the stronger status (optimal, non-optimal, none), halved between "
        r"non-optimal repairs and split by time between optimal ones, as in the "
        r"MiniZinc Challenge. "
        f"Total: {totals['lifted']:.2f} for Lifted, {totals['soft']:.2f} for CMPCS.}}\n"
        "\\label{tab:comparison}\n"
        "\\end{table*}"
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
