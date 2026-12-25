"""End-to-end Ariel course allocation experiments and report generation."""

import csv
import logging
from pathlib import Path
from statistics import mean, stdev
from time import perf_counter

from src.algorithms import (
    Algorithm1Matcher,
    Algorithm1Solution,
    BaselineMatcher,
    ILPMatcher,
    ParticipationMatcher,
)
from src.algorithms.participation import guaranteed_agents
from src.ariel_data import ArielDataLoader, fill_missing_course_schedule
from src.compliance import draw_compliant, evaluate_compliance
from src.models import AllocationEdge, AllocationInstance
from src.validator import MatchingValidator


# The budget beta is the total relaxation cost (see ArielDataLoader._discomfort_cost).
BUDGET_MODE = "discomfort"
DEFAULT_BUDGETS = tuple(range(0, 101, 5))
DEFAULT_DEMAND_LOADS = (0.01, 0.02, 0.03, 0.05, 0.08, 0.1)
DEFAULT_COMPLIANCE_RATES = (0.0, 0.25, 0.5, 0.75, 1.0)
# These demand loads also run the partial-compliance experiment.
COMPLIANCE_LOADS = (0.05, 0.1)
DEFAULT_REPETITIONS = 10
_METHOD_KEYS = ("baseline", "algorithm1", "snh_wb", "wnh_wb", "ilp")
LOGGER = logging.getLogger(__name__)


def run_pipeline(
    courses_path: str | Path,
    rooms_path: str | Path,
    output_dir: str | Path,
    seed: int = 42,
    repetitions: int = DEFAULT_REPETITIONS,
) -> dict[str, object]:
    """Run budget, demand-load, and compliance experiments and save the results.

    The budget experiment is deterministic and runs once. Demand instances are
    sampled, so each load is repeated with seeds seed, seed + 1, and so on. The
    compliance experiment uses the same seeds to draw who agrees to relax.
    """
    if repetitions < 1:
        raise ValueError("At least one repetition is required")
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)
    schedule_rows_filled = fill_missing_course_schedule(courses_path, seed=seed)
    loader = ArielDataLoader()
    validator = MatchingValidator()
    baseline_matcher = BaselineMatcher()
    algorithm1_matcher = Algorithm1Matcher()
    participation_matcher = ParticipationMatcher()
    ilp_matcher = ILPMatcher()

    original = loader.load(courses_path, rooms_path)
    started = perf_counter()
    baseline_count = len(baseline_matcher.solve(original))
    baseline_runtime = perf_counter() - started
    budgets = DEFAULT_BUDGETS
    budget_rows = []
    LOGGER.info(
        "Ariel graph: %d courses, %d room-time resources, %d hard edges, "
        "%d relaxable edges",
        len(original.agents),
        len(original.resources),
        len(original.compatible_edges),
        len(original.relaxable_edges),
    )

    for index, budget in enumerate(budgets, start=1):
        LOGGER.info("Budget experiment %d/%d: beta=%d", index, len(budgets), budget)
        started = perf_counter()
        algorithm1_solution = algorithm1_matcher.solve(original, budget, BUDGET_MODE)
        algorithm1_runtime = perf_counter() - started
        validator.validate_algorithm1(
            original,
            algorithm1_solution.assignments,
            algorithm1_solution.recommendations,
            budget,
            BUDGET_MODE,
        )
        _validate_strong_guarantee(
            baseline_count, algorithm1_solution, baseline_matcher, original
        )
        started = perf_counter()
        snh_wb_solution = participation_matcher.solve(
            original, budget, BUDGET_MODE, guarantee="SNH-WB"
        )
        snh_wb_runtime = perf_counter() - started
        validator.validate_participation_solution(
            original,
            snh_wb_solution.assignments,
            snh_wb_solution.recommendations,
            budget,
            BUDGET_MODE,
            "SNH-WB",
        )
        started = perf_counter()
        wnh_wb_solution = participation_matcher.solve(
            original, budget, BUDGET_MODE, guarantee="WNH-WB"
        )
        wnh_wb_runtime = perf_counter() - started
        validator.validate_participation_solution(
            original,
            wnh_wb_solution.assignments,
            wnh_wb_solution.recommendations,
            budget,
            BUDGET_MODE,
            "WNH-WB",
        )
        started = perf_counter()
        ilp_matching = ilp_matcher.solve(original, budget, BUDGET_MODE)
        ilp_runtime = perf_counter() - started
        validator.validate_ilp(original, ilp_matching, budget, BUDGET_MODE)
        algorithm1_count = len(algorithm1_solution.assignments)
        snh_wb_count = len(snh_wb_solution.assignments)
        wnh_wb_count = len(wnh_wb_solution.assignments)
        ilp_count = len(ilp_matching)
        _validate_ordering(
            baseline_count,
            algorithm1_count,
            snh_wb_count,
            wnh_wb_count,
            ilp_count,
        )
        budget_rows.append(
            _result_row(
                original,
                baseline_count,
                algorithm1_count,
                snh_wb_count,
                wnh_wb_count,
                ilp_count,
                budget,
                algorithm1_relaxations=len(algorithm1_solution.recommendations),
                snh_wb_relaxations=len(snh_wb_solution.recommendations),
                wnh_wb_relaxations=len(wnh_wb_solution.recommendations),
                experiment="budget",
                baseline_runtime=baseline_runtime,
                algorithm1_runtime=algorithm1_runtime,
                snh_wb_runtime=snh_wb_runtime,
                wnh_wb_runtime=wnh_wb_runtime,
                ilp_runtime=ilp_runtime,
            )
        )

    compliance_rows = []
    unlimited = _unlimited_budget(original)
    original_solutions = {
        "SNH-SB": algorithm1_matcher.solve(
            original, unlimited, BUDGET_MODE
        ).recommendations,
        "SNH-WB": participation_matcher.solve(
            original, unlimited, BUDGET_MODE, guarantee="SNH-WB"
        ).recommendations,
        "WNH-WB": participation_matcher.solve(
            original, unlimited, BUDGET_MODE, guarantee="WNH-WB"
        ).recommendations,
        "ILP": _relaxed_pairs(
            original, ilp_matcher.solve(original, unlimited, BUDGET_MODE)
        ),
    }
    for run_seed in range(seed, seed + repetitions):
        compliance_rows += _compliance_rows(
            original, original_solutions, "original", run_seed
        )

    demand_rows = []
    runs = [
        (demand_load, run_seed)
        for demand_load in DEFAULT_DEMAND_LOADS
        for run_seed in range(seed, seed + repetitions)
    ]
    for index, (demand_load, run_seed) in enumerate(runs, start=1):
        instance = loader.load(
            courses_path,
            rooms_path,
            demand_ratio=demand_load,
            seed=run_seed,
        )
        LOGGER.info(
            "Demand experiment %d/%d: requested load=%.3f, seed=%d (%d courses)",
            index,
            len(runs),
            demand_load,
            run_seed,
            len(instance.agents),
        )
        budget = _unlimited_budget(instance)
        started = perf_counter()
        baseline_count = len(baseline_matcher.solve(instance))
        baseline_runtime = perf_counter() - started
        started = perf_counter()
        algorithm1_solution = algorithm1_matcher.solve(instance, budget, BUDGET_MODE)
        algorithm1_runtime = perf_counter() - started
        validator.validate_algorithm1(
            instance,
            algorithm1_solution.assignments,
            algorithm1_solution.recommendations,
            budget,
            BUDGET_MODE,
        )
        _validate_strong_guarantee(
            baseline_count, algorithm1_solution, baseline_matcher, instance
        )
        started = perf_counter()
        snh_wb_solution = participation_matcher.solve(
            instance, budget, BUDGET_MODE, guarantee="SNH-WB"
        )
        snh_wb_runtime = perf_counter() - started
        validator.validate_participation_solution(
            instance,
            snh_wb_solution.assignments,
            snh_wb_solution.recommendations,
            budget,
            BUDGET_MODE,
            "SNH-WB",
        )
        started = perf_counter()
        wnh_wb_solution = participation_matcher.solve(
            instance, budget, BUDGET_MODE, guarantee="WNH-WB"
        )
        wnh_wb_runtime = perf_counter() - started
        validator.validate_participation_solution(
            instance,
            wnh_wb_solution.assignments,
            wnh_wb_solution.recommendations,
            budget,
            BUDGET_MODE,
            "WNH-WB",
        )
        started = perf_counter()
        ilp_matching = ilp_matcher.solve(instance, budget, BUDGET_MODE)
        ilp_runtime = perf_counter() - started
        validator.validate_ilp(instance, ilp_matching, budget, BUDGET_MODE)
        algorithm1_count = len(algorithm1_solution.assignments)
        snh_wb_count = len(snh_wb_solution.assignments)
        wnh_wb_count = len(wnh_wb_solution.assignments)
        ilp_count = len(ilp_matching)
        _validate_ordering(
            baseline_count,
            algorithm1_count,
            snh_wb_count,
            wnh_wb_count,
            ilp_count,
        )
        demand_rows.append(
            _result_row(
                instance,
                baseline_count,
                algorithm1_count,
                snh_wb_count,
                wnh_wb_count,
                ilp_count,
                budget,
                algorithm1_relaxations=len(algorithm1_solution.recommendations),
                snh_wb_relaxations=len(snh_wb_solution.recommendations),
                wnh_wb_relaxations=len(wnh_wb_solution.recommendations),
                experiment="demand",
                demand_load=demand_load,
                seed=run_seed,
                baseline_runtime=baseline_runtime,
                algorithm1_runtime=algorithm1_runtime,
                snh_wb_runtime=snh_wb_runtime,
                wnh_wb_runtime=wnh_wb_runtime,
                ilp_runtime=ilp_runtime,
            )
        )

        if demand_load in COMPLIANCE_LOADS:
            compliance_rows += _compliance_rows(
                instance,
                {
                    "SNH-SB": algorithm1_solution.recommendations,
                    "SNH-WB": snh_wb_solution.recommendations,
                    "WNH-WB": wnh_wb_solution.recommendations,
                    "ILP": _relaxed_pairs(instance, ilp_matching),
                },
                demand_load,
                run_seed,
            )

    budget_csv = output_path / "budget_experiment.csv"
    demand_csv = output_path / "demand_experiment.csv"
    demand_summary_csv = output_path / "demand_summary.csv"
    demand_summary = _summarize_demand(demand_rows)
    LOGGER.info("Writing experiment tables and publication figures to %s", output_path)
    _write_csv(budget_csv, budget_rows)
    _write_csv(demand_csv, demand_rows)
    _write_csv(demand_summary_csv, demand_summary)
    compliance_csv = output_path / "compliance_experiment.csv"
    compliance_summary_csv = output_path / "compliance_summary.csv"
    compliance_summary = _summarize_compliance(compliance_rows)
    _write_csv(compliance_csv, compliance_rows)
    _write_csv(compliance_summary_csv, compliance_summary)
    figure_paths = (
        *_save_figures(budget_rows, demand_summary, output_path),
        _save_compliance_figure(compliance_summary, output_path),
    )

    summary = {
        "courses_input": str(Path(courses_path).resolve()),
        "rooms_input": str(Path(rooms_path).resolve()),
        "schedule_rows_filled": schedule_rows_filled,
        "agents": len(original.agents),
        "resources": len(original.resources),
        "hard_edges": len(original.compatible_edges),
        "relaxable_edges": len(original.relaxable_edges),
        "budget_csv": str(budget_csv.resolve()),
        "demand_csv": str(demand_csv.resolve()),
        "demand_summary_csv": str(demand_summary_csv.resolve()),
        "compliance_csv": str(compliance_csv.resolve()),
        "compliance_summary_csv": str(compliance_summary_csv.resolve()),
        "demand_seeds": list(range(seed, seed + repetitions)),
        "figures": [str(path.resolve()) for path in figure_paths],
    }
    return summary


def _unlimited_budget(instance: AllocationInstance) -> float:
    """A budget large enough to allow every relaxation at once."""
    return sum(edge.relaxation_cost for edge in instance.relaxable_edges)


def _relaxed_pairs(
    instance: AllocationInstance, matching: dict[str, str]
) -> tuple[tuple[str, str], ...]:
    relaxable = {(edge.agent_id, edge.resource_id) for edge in instance.relaxable_edges}
    return tuple(pair for pair in matching.items() if pair in relaxable)


def _compliance_rows(
    instance: AllocationInstance,
    recommendations: dict[str, tuple[tuple[str, str], ...]],
    demand_load: float | str,
    seed: int,
) -> list[dict[str, int | float | str]]:
    """Evaluate every method and compliance rate for one instance and one draw."""
    guaranteed_before = guaranteed_agents(
        instance.agents, instance.resources, set(instance.compatible_edges)
    )
    baseline = len(BaselineMatcher().solve(instance))
    rows = []
    for method, asked in recommendations.items():
        for rate in DEFAULT_COMPLIANCE_RATES:
            compliant = draw_compliant(asked, rate, seed)
            result = evaluate_compliance(instance, compliant, guaranteed_before)
            _validate_compliance(method, rate, result)
            gain = result["matches"] - baseline
            rows.append(
                {
                    "demand_load": demand_load,
                    "seed": seed,
                    "method": method,
                    "compliance_rate": rate,
                    "agent_count": len(instance.agents),
                    "baseline_matches": baseline,
                    "asked": len(asked),
                    "complied": len(compliant),
                    "matches": result["matches"],
                    "percent": _percentage(result["matches"], len(instance.agents)),
                    "gain": gain,
                    "gain_per_relaxer": gain / len(compliant) if compliant else "",
                    "unprotected_relaxers": result["unprotected_relaxers"],
                    "harmed_agents": result["harmed_agents"],
                }
            )
    return rows


def _validate_compliance(method: str, rate: float, result: dict[str, int]) -> None:
    """Fail if a paper method breaks a promise that its guarantee covers."""
    if method == "ILP":
        return
    if (method != "WNH-WB" or rate == 1) and result["harmed_agents"]:
        raise ValueError(f"{method} no-harm guarantee broken at compliance {rate}")
    if (method == "SNH-SB" or rate == 1) and result["unprotected_relaxers"]:
        raise ValueError(f"{method} relaxer guarantee broken at compliance {rate}")


def _summarize_compliance(
    rows: list[dict[str, int | float | str]],
) -> list[dict[str, int | float | str]]:
    """Mean and sample standard deviation per load, method, and compliance rate."""
    keys = ("demand_load", "method", "compliance_rate")
    groups: dict[tuple, list[dict[str, int | float | str]]] = {}
    for row in rows:
        groups.setdefault(tuple(row[key] for key in keys), []).append(row)
    columns = (
        "asked", "complied", "matches", "percent", "gain", "gain_per_relaxer",
        "unprotected_relaxers", "harmed_agents",
    )
    summary = []
    for group_key, group in groups.items():
        row = dict(zip(keys, group_key)) | {"repetitions": len(group)}
        for column in columns:
            values = [item[column] for item in group if item[column] != ""]
            row[column] = mean(values) if values else ""
            row[f"{column}_std"] = stdev(values) if len(values) > 1 else 0.0
        summary.append(row)
    return summary


def _validate_strong_guarantee(
    baseline_count: int,
    solution: Algorithm1Solution,
    matcher: BaselineMatcher,
    instance: AllocationInstance,
) -> None:
    """Check SNH-SB on the full graph through its sufficient size condition.

    If n recommendations raise the maximum matching by exactly n, each one adds
    exactly one match, so every subset keeps both strong guarantees.
    """
    recommended = set(solution.recommendations)
    expanded = AllocationInstance(
        instance.agents,
        instance.resources,
        tuple(
            AllocationEdge(*pair, "compatible")
            for pair in (*instance.compatible_edges, *recommended)
        ),
    )
    if len(matcher.solve(expanded)) != baseline_count + len(recommended):
        raise ValueError("SNH-SB strong participation guarantee is not satisfied")


def _summarize_demand(
    rows: list[dict[str, int | float | str]],
) -> list[dict[str, int | float | str]]:
    """Average repeated demand runs and report the sample standard deviation."""
    groups: dict[float, list[dict[str, int | float | str]]] = {}
    for row in rows:
        groups.setdefault(row["demand_load"], []).append(row)
    columns = [f"{method}_matches" for method in _METHOD_KEYS]
    columns += [f"{method}_percent" for method in _METHOD_KEYS]
    columns += [f"{method}_relaxations" for method in _METHOD_KEYS[1:4]]
    columns += [f"{method}_runtime_seconds" for method in _METHOD_KEYS]
    # Paired by seed: the gap is measured between methods on the same instance.
    gaps = {
        f"{method}_minus_algorithm1": f"{method}_matches"
        for method in _METHOD_KEYS[2:]
    }
    summary = []
    for demand_load, group in groups.items():
        row: dict[str, int | float | str] = {
            "demand_load": demand_load,
            "agent_count": group[0]["agent_count"],
            "repetitions": len(group),
            "seeds": ";".join(str(item["seed"]) for item in group),
        }
        series = {column: [item[column] for item in group] for column in columns}
        series |= {
            name: [item[column] - item["algorithm1_matches"] for item in group]
            for name, column in gaps.items()
        }
        for name, values in series.items():
            row[name] = mean(values)
            row[f"{name}_std"] = stdev(values) if len(values) > 1 else 0.0
        summary.append(row)
    return summary


def _validate_ordering(
    baseline: int,
    snh_sb: int,
    snh_wb: int,
    wnh_wb: int,
    ilp: int,
) -> None:
    if not baseline <= snh_sb <= snh_wb <= wnh_wb <= ilp:
        raise ValueError(
            "Allocation invariant failed: expected Baseline <= SNH-SB <= "
            f"SNH-WB <= WNH-WB <= ILP, got "
            f"{baseline}, {snh_sb}, {snh_wb}, {wnh_wb}, {ilp}"
        )


def _result_row(
    instance: AllocationInstance,
    baseline: int,
    algorithm1: int,
    snh_wb: int,
    wnh_wb: int,
    ilp: int,
    budget: int,
    algorithm1_relaxations: int,
    snh_wb_relaxations: int,
    wnh_wb_relaxations: int,
    experiment: str,
    demand_load: float | None = None,
    seed: int | None = None,
    baseline_runtime: float = 0.0,
    algorithm1_runtime: float = 0.0,
    snh_wb_runtime: float = 0.0,
    wnh_wb_runtime: float = 0.0,
    ilp_runtime: float = 0.0,
) -> dict[str, int | float | str]:
    agent_count = len(instance.agents)
    row: dict[str, int | float | str] = {
        "experiment": experiment,
        "budget_beta": budget,
        "demand_load": demand_load if demand_load is not None else "",
        "seed": seed if seed is not None else "",
        "actual_demand_load": (
            agent_count / len(instance.resources) if instance.resources else 0.0
        ),
        "agent_count": agent_count,
        "resource_count": len(instance.resources),
        "hard_edge_count": len(instance.compatible_edges),
        "relaxable_edge_count": len(instance.relaxable_edges),
        "baseline_matches": baseline,
        "algorithm1_matches": algorithm1,
        "snh_wb_matches": snh_wb,
        "wnh_wb_matches": wnh_wb,
        "ilp_matches": ilp,
        "baseline_percent": _percentage(baseline, agent_count),
        "algorithm1_percent": _percentage(algorithm1, agent_count),
        "snh_wb_percent": _percentage(snh_wb, agent_count),
        "wnh_wb_percent": _percentage(wnh_wb, agent_count),
        "ilp_percent": _percentage(ilp, agent_count),
        "algorithm1_relaxations": algorithm1_relaxations,
        "snh_wb_relaxations": snh_wb_relaxations,
        "wnh_wb_relaxations": wnh_wb_relaxations,
        "baseline_runtime_seconds": baseline_runtime,
        "algorithm1_runtime_seconds": algorithm1_runtime,
        "snh_wb_runtime_seconds": snh_wb_runtime,
        "wnh_wb_runtime_seconds": wnh_wb_runtime,
        "ilp_runtime_seconds": ilp_runtime,
    }
    return row


def _percentage(matched: int, total: int) -> float:
    return 100 * matched / total if total else 0.0


def _write_csv(path: Path, rows: list[dict[str, int | float | str]]) -> None:
    if not rows:
        raise ValueError(f"Refusing to write an empty experiment table: {path}")
    with path.open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def _save_figures(
    budget_rows: list[dict[str, int | float | str]],
    demand_rows: list[dict[str, int | float | str]],
    output_dir: Path,
) -> tuple[Path, Path, Path]:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    # SNH-SB stands for the three paper methods, whose lines nearly coincide here.
    # Their differences are shown in the demand difference figure.
    methods = (
        ("baseline_percent", "Baseline", "#526D82", "o", "--"),
        ("algorithm1_percent", "Algorithm 1 (SNH-SB)", "#E07A5F", "s", "-"),
        ("ilp_percent", "ILP", "#2A9D8F", "^", ":"),
    )
    budget_path = output_dir / "figure1.png"
    _plot_comparison_figure(
        plt,
        budget_rows,
        "budget_beta",
        "Relaxation budget β (total cost)",
        "Course allocation by relaxation budget",
        methods,
        budget_path,
        "Each line represents one method and shows the share of courses assigned "
        "as the relaxation budget grows. The budget is the total cost of the "
        "relaxations.",
        y_limits=(80, 100),
    )
    demand_path = output_dir / "figure2.png"
    _plot_comparison_figure(
        plt,
        demand_rows,
        "demand_load",
        "System demand load (courses / room-time slots)",
        "Course allocation by system demand load",
        methods,
        demand_path,
        "Each line represents one method and shows the share of courses assigned "
        "as demand increases. Points are means over repeated random samples; "
        "bars show one standard deviation.",
        y_limits=(70, 100),
    )
    demand_difference_path = output_dir / "figure3.png"
    _plot_method_differences(
        plt,
        demand_rows,
        "demand_load",
        "System demand load (courses / room-time slots)",
        "How many courses does the strong guarantee cost?",
        demand_difference_path,
        "Zero means a tie with SNH-SB. Averages over repeated random samples;\n"
        "standard deviations are in demand_summary.csv.",
    )
    return budget_path, demand_path, demand_difference_path


def _save_compliance_figure(
    rows: list[dict[str, int | float | str]], output_dir: Path
) -> Path:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    load = rows[-1]["demand_load"]
    # Label position: horizontal centre, vertical offset from the line in points.
    methods = (
        ("ILP", "#2A9D8F", 2.0, 8),
        ("SNH-WB", "#7B61A8", 2.0, -26),
        ("WNH-WB", "#D99A2B", 2.0, 8),
        ("SNH-SB", "#E07A5F", 3.4, 8),
    )
    figure, axis = plt.subplots(figsize=(8.0, 5.2))
    for method, color, width, offset in methods:
        points = [
            row
            for row in rows
            if row["demand_load"] == load and row["method"] == method
        ]
        if not points:
            continue
        x_values = [100 * row["compliance_rate"] for row in points]
        y_values = [row["unprotected_relaxers"] for row in points]
        axis.plot(
            x_values,
            y_values,
            marker="o",
            markersize=6,
            color=color,
            linewidth=width,
            clip_on=False,
            zorder=5,
        )
        # Label the line itself, midway between its 50% and 75% points.
        axis.annotate(
            method,
            (
                (x_values[-3] + x_values[-2]) / 2,
                (y_values[-3] + y_values[-2]) / 2,
            ),
            xytext=(0, offset),
            textcoords="offset points",
            ha="center",
            color=color,
            fontsize=11,
            fontweight="bold",
        )
    axis.set(
        xlabel="Asked courses that agree to relax (%)",
        ylabel="Courses that relaxed but have\nno guaranteed room (average)",
        title="Who keeps the promise when some courses refuse?",
        xticks=[0, 25, 50, 75, 100],
    )
    axis.margins(y=0.12)
    axis.set_ylim(bottom=0)
    _style_plot_axis(axis)
    figure.tight_layout(rect=(0, 0.1, 1, 1))
    figure.text(
        0.5,
        0.025,
        f"Lower is better; zero means every course that relaxed is guaranteed a room. Load {load:g}, "
        "averages over\nrepeated random draws. Standard deviations are in "
        "compliance_summary.csv.",
        ha="center",
        fontsize=9,
        color="#475569",
    )
    path = output_dir / "figure4.png"
    figure.savefig(path, dpi=300, bbox_inches="tight")
    plt.close(figure)
    return path


def _plot_comparison_figure(
    pyplot,
    rows: list[dict[str, int | float | str]],
    x_column: str,
    x_label: str,
    title: str,
    methods: tuple[tuple[str, str, str, str, str], ...],
    path: Path,
    caption: str,
    y_limits: tuple[float, float] = (0, 100),
) -> None:
    figure, axis = pyplot.subplots(figsize=(8.0, 5.2))
    x_values = [row[x_column] for row in rows]

    for column, label, color, marker, linestyle in methods:
        axis.errorbar(
            x_values,
            [row[column] for row in rows],
            yerr=_error_values(rows, column),
            capsize=3,
            marker=marker,
            markersize=7,
            markeredgecolor="white",
            markeredgewidth=0.8,
            color=color,
            linestyle=linestyle,
            linewidth=2.4,
            label=label,
            zorder=3,
        )
    axis.set(
        xlabel=x_label,
        ylabel="Matched courses (%)",
        ylim=y_limits,
        title=title,
    )
    _style_plot_axis(axis)
    axis.legend(frameon=False, loc="center right", fontsize=9)
    figure.tight_layout(rect=(0, 0.13, 1, 1))
    figure.text(
        0.5,
        0.035,
        caption,
        ha="center",
        va="bottom",
        wrap=True,
        fontsize=9,
        color="#475569",
    )
    figure.savefig(path, dpi=300, bbox_inches="tight")
    pyplot.close(figure)


def _plot_method_differences(
    pyplot,
    rows: list[dict[str, int | float | str]],
    x_column: str,
    x_label: str,
    title: str,
    path: Path,
    caption: str,
) -> None:
    def gaps(method: str) -> list[float]:
        return [
            row.get(
                f"{method}_minus_algorithm1",
                row[f"{method}_matches"] - row["algorithm1_matches"],
            )
            for row in rows
        ]

    series = [("SNH-WB", "#7B61A8", gaps("snh_wb"))]
    if gaps("wnh_wb") == gaps("ilp"):
        series.append(("WNH-WB and ILP (same result)", "#2A9D8F", gaps("ilp")))
    else:
        series.append(("WNH-WB", "#D99A2B", gaps("wnh_wb")))
        series.append(("ILP", "#2A9D8F", gaps("ilp")))

    figure, axis = pyplot.subplots(figsize=(8.0, 5.2))
    width = 0.76 / len(series)
    for index, (label, color, values) in enumerate(series):
        offset = (index - (len(series) - 1) / 2) * width
        bars = axis.bar(
            [position + offset for position in range(len(rows))],
            values,
            width=width * 0.94,
            color=color,
            label=label,
        )
        axis.bar_label(
            bars,
            labels=[f"{value:.1f}".removesuffix(".0") for value in values],
            padding=2,
            fontsize=10,
            color="#334155",
        )
    axis.set(
        xlabel=x_label,
        ylabel="Extra courses placed\ncompared with SNH-SB",
        title=title,
        xticks=range(len(rows)),
        xticklabels=[f"{row[x_column]:g}" for row in rows],
    )
    axis.margins(y=0.12)
    axis.legend(frameon=False, loc="upper left", fontsize=10)
    _style_plot_axis(axis)
    axis.grid(False)
    axis.set_yticks([])
    axis.spines["left"].set_visible(False)
    figure.tight_layout(rect=(0, 0.1, 1, 1))
    figure.text(
        0.5,
        0.025,
        caption,
        ha="center",
        fontsize=9,
        color="#475569",
    )
    figure.savefig(path, dpi=300, bbox_inches="tight")
    pyplot.close(figure)


def _error_values(
    rows: list[dict[str, int | float | str]], column: str
) -> list[float] | None:
    if any(f"{column}_std" not in row for row in rows):
        return None
    return [row[f"{column}_std"] for row in rows]


def _style_plot_axis(axis) -> None:
    axis.set_axisbelow(True)
    axis.grid(axis="y", color="#E5E7EB", linewidth=0.8)
    axis.spines["top"].set_visible(False)
    axis.spines["right"].set_visible(False)
    for spine in ("left", "bottom"):
        axis.spines[spine].set_color("#CBD5E1")
    axis.tick_params(colors="#334155")
