#!/usr/bin/env python3

import argparse
import json
import os

NAME_MAP = {
    "FREEDA": "FREEDA",
    "aircraft": "Aircraft",
    "fixtures": "Fixtures",
    "ihtc-2024-kletzander": "IHTC",
    "tsptw": "TSPTW",
    "EchoSched": "EchoSched"
}

ORDER = [
    "FREEDA",
    "aircraft",
    "fixtures",
    "ihtc-2024-kletzander",
    "tsptw",
    "EchoSched"
]

def fmt_int(value):
    return "N/A" if value is None else str(int(value))

def fmt_float(value):
    return "N/A" if value is None else f"{value:.2f}"


def fmt_hamming(hamming, percentage):
    """
    Mean Hamming distance (as the mean core size) with, in parentheses, the
    mean percentage of changed parameters over the lifted ones (two decimals).
    """
    if hamming is None:
        return "N/A"
    if percentage is None:
        return f"{hamming}"
    return rf"{hamming} ({percentage:.2f}\%)"


def fmt_distance(value):
    """Distance (in [0, 1]) with three decimals, missing values as N/A."""
    return "N/A" if value is None else f"{value:.3f}"


# Time limit (in seconds) of each solver call
TIME_LIMIT = 60


def fmt_runtime(value):
    """Runtime in seconds, or $T$ when it exceeds the time limit."""
    if value is not None and value > TIME_LIMIT:
        return "$T$"
    return fmt_float(value)

# MiniZinc statuses of the repairs, with the abbreviation and the description
# used in the caption (only for the statuses that occur)
STATUSES = {
    "SATISFIABLE": ("SAT", "a repair found within the time limit but not proven optimal"),
    "UNKNOWN": ("UNK", "no repair found within the time limit"),
    "UNSATISFIABLE": ("UNSAT", "a proof that no repair exists"),
    "ERROR": ("ERR", "an error during the recovery"),
}


def status_caption(data):
    """
    Sentence of the caption summarizing the statuses of the repairs: the
    problems with instances whose repair is not proven optimal, with their
    statuses.
    """
    exceptions = []
    used = []
    for key in ORDER:
        if key not in data:
            continue
        counts = [
            (status, n)
            for status, n in sorted(data[key]["statuses"].items())
            if n > 0 and status != "OPTIMAL"
        ]
        if counts:
            parts = []
            for status, n in counts:
                abbreviation = STATUSES.get(status, (status, None))[0]
                parts.append(f"{n} {abbreviation}")
                if status not in used:
                    used.append(status)
            exceptions.append(f"{NAME_MAP[key]} ({', '.join(parts)})")

    if not exceptions:
        return "The repair is proven optimal on every instance."

    def join(items):
        return items[0] if len(items) == 1 else ", ".join(items[:-1]) + " and " + items[-1]

    known = [s for s in used if s in STATUSES]
    legend = join([f"{STATUSES[s][0]} denotes {STATUSES[s][1]}" for s in known]) if known else ""
    return (
        "The repair is proven optimal on every instance except "
        + join(exceptions)
        + (f", where {legend}." if legend else ".")
    )


def generate_table(data):
    groups = [2, 3, 3, 2]

    def hhline(char):
        """Horizontal rule over all the column groups ("~" none, "-" all)."""
        return r"\hhline{" + char + "|" + "|".join(char * n for n in groups) + "}"

    lines = [
        r"\begin{table*}[t]",
        r"\centering",
        r"\begin{tabular}{l|" + "|".join("c" * n for n in groups) + "}",
        hhline("~"),
        r"\multirow{2}{*}{\centering Problem} &"
        r"\multicolumn{2}{c|}{Parameters} &"
        r"\multicolumn{3}{c|}{Core Size} &"
        r"\multicolumn{3}{c|}{Runtime} &"
        r"\multicolumn{2}{c}{Distance}\\",
        hhline("~"),
        r"&"
        r"Perturbed & Lifted &"
        r"Min & Mean & Max & "
        r"Min & Mean & Max & "
        r"Norm. $\ell_1$ & Hamming\\",
        hhline("-"),
    ]

    for key in ORDER:
        if key not in data:
            continue

        d = data[key]

        modified = (
            None
            if d["originalParameterModified"] == 0
            else d["originalParameterModified"]
        )

        lines.append(
            f'{NAME_MAP[key]}'
            f' & {fmt_int(modified)}'
            f' & {fmt_int(round(d["liftedParameters"]) if d["liftedParameters"] is not None else None)}'
            f' & {d["minCoreVariables"]}'
            f' & {d["meanCoreVariables"]}'
            f' & {d["maxCoreVariables"]}'
            f' & {fmt_runtime(d["minTotalDuration"])}'
            f' & {fmt_runtime(d["avgTotalDuration"])}'
            f' & {fmt_runtime(d["maxTotalDuration"])}'
            f' & {fmt_distance(d.get("meanDistance"))}'
            f' & {fmt_hamming(d.get("meanHamming"), d.get("meanHammingPercentage"))}\\\\'
        )

    lines.extend(
        [
            hhline("~"),
            r"\end{tabular}",
            r"\caption{Feasibility recovery (five infeasible instances per problem). "
            r"\emph{Perturbed}: parameters changed to make a feasible instance infeasible "
            r"(N/A for FREEDA, generated infeasible); "
            r"\emph{Lifted}: lifted parameters, to which percentages refer "
            r"(mean for FREEDA, whose instances differ in size); "
            r"\emph{Core Size}: parameters revoked in an instance, over all its cores "
            r"(min, arithmetic mean, max); "
            r"\emph{Runtime}: duration (s) of the whole recovery, summed over all calls "
            r"to \textsc{Minimize} (min, geometric mean, max); "
            r"$T$: timeout reached (\Cref{alg:fr} returns $SAT$); "
            r"\emph{Norm.\ $\ell_1$}: mean change of a modified parameter over its domain width; "
            r"\emph{Hamming}: mean number of modified parameters.}",
            r"\label{tab:recovery}",
            r"\end{table*}",
        ]
    )

    return "\n".join(lines)

def fmt_iterations(minimum, maximum):
    """Range of iterations, or a single value when it does not vary."""
    return str(minimum) if minimum == maximum else f"{minimum}--{maximum}"


def fmt_percentage(value):
    """Fraction as a percentage with one decimal, missing values as N/A."""
    return "N/A" if value is None else f"{100 * value:.1f}\\%"


def generate_flat_status_table(data):
    """
    Table with the iterations of the runs (i.e. the flattenings of the lifted
    model), their flattening time (minimum, geometric mean and maximum, summed
    over the MiniZinc executions of each run) and the fraction of the overall
    time spent in flattening.
    """
    lines = [
        r"\begin{table*}[t]",
        r"\centering",
        r"\begin{tabular}{l|c|ccc|c}",
        r"\multirow{2}{*}{Problem}",
        r"& \multirow{2}{*}{Iter.}",
        r"& \multicolumn{3}{c|}{Flat Time}",
        r"& \multirow{2}{*}{Flat Share}\\",
        r"& & Min & Mean & Max & \\",
        r"\hline",
    ]
    for key in ORDER:
        if key not in data:
            continue
        d = data[key]
        lines.append(
            f'{NAME_MAP[key]}'
            f' & {fmt_iterations(d["minIterations"], d["maxIterations"])}'
            f' & {fmt_float(d.get("minFlatTime"))}'
            f' & {fmt_float(d.get("meanFlatTime"))}'
            f' & {fmt_float(d.get("maxFlatTime"))}'
            f' & {fmt_percentage(d.get("flatShare"))}'
            r"\\"
        )
    lines += [
        r"\end{tabular}",
        r"\caption{Flattening times of the feasibility-recovery experiments of",
        r"\Cref{tab:recovery}. \emph{Iter.}\ is the range of iterations of \fr, \ie of",
        r"flattenings of the lifted model, per run; \emph{Flat Time} is the flattening",
        r"time of each run, summed over its iterations, aggregated over the five runs",
        r"by minimum, geometric mean, and maximum; \emph{Flat Share} is the fraction of",
        r"the overall time (flattening and search), summed over the five runs, spent in",
        r"flattening.}",
        r"\label{tab:recovery-flat}",
        r"\end{table*}",
    ]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(
        description="Generate a LaTeX table from the experiment summary JSON."
    )
    parser.add_argument(
        "input_json",
        help="Path to the input JSON file.",
    )
    parser.add_argument(
        "output_tex",
        help="Path to the output .tex file.",
    )

    args = parser.parse_args()

    with open(args.input_json, "r") as f:
        data = json.load(f)

    latex = generate_table(data)

    # Iterations and timeouts are not in the table: (min, mean, max)
    # iterations and the timeouts of the main solver for each benchmark
    print("Iterations (min, mean, max) and main solver timeouts:")
    for key in ORDER:
        if key in data:
            d = data[key]
            print(
                f'  {NAME_MAP[key]}: ({d["minIterations"]}, {d["meanIterations"]}, {d["maxIterations"]}), '
                f'timeouts {d["mainSolverTimeouts"]}/{d["runs"]}'
            )

    # Mean core size as a percentage of the lifted parameters (for the text),
    # and the range of the lifted parameters when it varies between instances
    print("Mean core size (% of the lifted parameters):")
    for key in ORDER:
        if key in data:
            d = data[key]
            lifted_range = (
                f' (lifted {d["minLiftedParameters"]}--{d["maxLiftedParameters"]})'
                if d.get("minLiftedParameters") != d.get("maxLiftedParameters")
                else ""
            )
            print(f'  {NAME_MAP[key]}: {d["meanCoreVariables"]} ({d.get("meanCorePercentage")}%){lifted_range}')

    with open(args.output_tex, "w") as f:
        f.write(latex)

    # Flattening times and shares, next to the table
    flat_status = os.path.join(os.path.dirname(args.output_tex), "flat_status_table.tex")
    with open(flat_status, "w") as f:
        f.write(generate_flat_status_table(data))


if __name__ == "__main__":
    main()
