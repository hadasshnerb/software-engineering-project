"""End-to-end Ariel course allocation experiments and report generation."""

import csv
import logging
from pathlib import Path
from time import perf_counter

from src.algorithms import (
    Algorithm1Matcher,
    BaselineMatcher,
    ILPMatcher,
    ParticipationMatcher,
)
from src.ariel_data import ArielDataLoader, fill_missing_course_schedule
from src.models import AllocationInstance
from src.validator import MatchingValidator


DEFAULT_BUDGETS = (0, 5, 10, 15, 20, 25, 30, 35)
DEFAULT_DEMAND_LOADS = (0.01, 0.02, 0.03, 0.05, 0.08, 0.1)
LOGGER = logging.getLogger(__name__)


def run_pipeline(
    courses_path: str | Path,
    rooms_path: str | Path,
    output_dir: str | Path,
    seed: int = 42,
) -> dict[str, object]:
    """Run budget and demand-load experiments and save tables and figures."""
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
        algorithm1_solution = algorithm1_matcher.solve(original, budget)
        algorithm1_runtime = perf_counter() - started
        validator.validate_algorithm1(
            original,
            algorithm1_solution.assignments,
            algorithm1_solution.recommendations,
            budget,
        )
        started = perf_counter()
        snh_wb_solution = participation_matcher.solve(
            original, budget, guarantee="SNH-WB"
        )
        snh_wb_runtime = perf_counter() - started
        validator.validate_participation_solution(
            original,
            snh_wb_solution.assignments,
            snh_wb_solution.recommendations,
            budget,
            "size",
            "SNH-WB",
        )
        started = perf_counter()
        wnh_wb_solution = participation_matcher.solve(
            original, budget, guarantee="WNH-WB"
        )
        wnh_wb_runtime = perf_counter() - started
        validator.validate_participation_solution(
            original,
            wnh_wb_solution.assignments,
            wnh_wb_solution.recommendations,
            budget,
            "size",
            "WNH-WB",
        )
        started = perf_counter()
        ilp_matching = ilp_matcher.solve(original, budget)
        ilp_runtime = perf_counter() - started
        validator.validate_ilp(original, ilp_matching, budget)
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

    demand_rows = []
    for index, demand_load in enumerate(DEFAULT_DEMAND_LOADS, start=1):
        instance = loader.load(
            courses_path,
            rooms_path,
            demand_ratio=demand_load,
            seed=seed,
        )
        LOGGER.info(
            "Demand experiment %d/%d: requested load=%.3f (%d courses)",
            index,
            len(DEFAULT_DEMAND_LOADS),
            demand_load,
            len(instance.agents),
        )
        budget = min(len(instance.agents), len(instance.resources))
        started = perf_counter()
        baseline_count = len(baseline_matcher.solve(instance))
        baseline_runtime = perf_counter() - started
        started = perf_counter()
        algorithm1_solution = algorithm1_matcher.solve(instance, budget)
        algorithm1_runtime = perf_counter() - started
        validator.validate_algorithm1(
            instance,
            algorithm1_solution.assignments,
            algorithm1_solution.recommendations,
            budget,
        )
        started = perf_counter()
        snh_wb_solution = participation_matcher.solve(
            instance, budget, guarantee="SNH-WB"
        )
        snh_wb_runtime = perf_counter() - started
        validator.validate_participation_solution(
            instance,
            snh_wb_solution.assignments,
            snh_wb_solution.recommendations,
            budget,
            "size",
            "SNH-WB",
        )
        started = perf_counter()
        wnh_wb_solution = participation_matcher.solve(
            instance, budget, guarantee="WNH-WB"
        )
        wnh_wb_runtime = perf_counter() - started
        validator.validate_participation_solution(
            instance,
            wnh_wb_solution.assignments,
            wnh_wb_solution.recommendations,
            budget,
            "size",
            "WNH-WB",
        )
        started = perf_counter()
        ilp_matching = ilp_matcher.solve(instance, budget)
        ilp_runtime = perf_counter() - started
        validator.validate_ilp(instance, ilp_matching, budget)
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
                baseline_runtime=baseline_runtime,
                algorithm1_runtime=algorithm1_runtime,
                snh_wb_runtime=snh_wb_runtime,
                wnh_wb_runtime=wnh_wb_runtime,
                ilp_runtime=ilp_runtime,
            )
        )

    budget_csv = output_path / "budget_experiment.csv"
    demand_csv = output_path / "demand_experiment.csv"
    LOGGER.info("Writing experiment tables and publication figures to %s", output_path)
    _write_csv(budget_csv, budget_rows)
    _write_csv(demand_csv, demand_rows)
    figure_paths = _save_figures(budget_rows, demand_rows, output_path)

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
        "figures": [str(path.resolve()) for path in figure_paths],
    }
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
) -> tuple[Path, Path, Path, Path]:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    methods = (
        ("baseline_percent", "Baseline", "#526D82", "o", "--"),
        ("algorithm1_percent", "SNH-SB", "#E07A5F", "s", "-"),
        ("snh_wb_percent", "SNH-WB", "#7B61A8", "D", ":"),
        ("wnh_wb_percent", "WNH-WB", "#D99A2B", "v", "-."),
        ("ilp_percent", "ILP", "#2A9D8F", "^", "-."),
    )
    budget_path = output_dir / "figure1.png"
    _plot_comparison_figure(
        plt,
        budget_rows,
        "budget_beta",
        "Relaxation budget, β",
        "Course allocation by relaxation budget",
        methods,
        budget_path,
        "Each line represents one method and shows the share of courses assigned "
        "as the relaxation budget grows. Higher values mean more courses are assigned.",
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
        "as demand increases. Higher values mean more courses are assigned.",
    )
    budget_difference_path = output_dir / "figure3.png"
    _plot_method_differences(
        plt,
        budget_rows,
        "budget_beta",
        "Relaxation budget, β",
        "Method differences by relaxation budget",
        budget_difference_path,
        "Each line shows additional courses assigned compared with SNH-SB. "
        "Zero means the methods tie; higher values mean more courses than SNH-SB.",
    )
    demand_difference_path = output_dir / "figure4.png"
    _plot_method_differences(
        plt,
        demand_rows,
        "demand_load",
        "System demand load (courses / room-time slots)",
        "Method differences by demand",
        demand_difference_path,
        "Each line shows additional courses assigned compared with SNH-SB. "
        "Zero means the methods tie; higher values mean more courses than SNH-SB.",
    )
    return budget_path, demand_path, budget_difference_path, demand_difference_path


def _plot_comparison_figure(
    pyplot,
    rows: list[dict[str, int | float | str]],
    x_column: str,
    x_label: str,
    title: str,
    methods: tuple[tuple[str, str, str, str, str], ...],
    path: Path,
    caption: str,
) -> None:
    figure, axis = pyplot.subplots(figsize=(8.0, 5.2))
    x_values = [row[x_column] for row in rows]

    for column, label, color, marker, linestyle in methods:
        axis.plot(
            x_values,
            [row[column] for row in rows],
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
        ylim=(0, 100),
        title=title,
    )
    _style_plot_axis(axis)
    axis.legend(frameon=False, loc="lower left", fontsize=9)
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
    from matplotlib.ticker import MaxNLocator

    methods = (
        ("snh_wb_matches", "SNH-WB − SNH-SB", "#7B61A8", "D", ":"),
        ("wnh_wb_matches", "WNH-WB − SNH-SB", "#D99A2B", "v", "-."),
        ("ilp_matches", "ILP − SNH-SB", "#2A9D8F", "^", "-."),
    )
    figure, axis = pyplot.subplots(figsize=(8.0, 5.2))
    x_values = [row[x_column] for row in rows]
    differences = []
    for column, label, color, marker, linestyle in methods:
        values = [
            int(row[column]) - int(row["algorithm1_matches"])
            for row in rows
        ]
        differences.extend(values)
        axis.plot(
            x_values,
            values,
            marker=marker,
            markersize=6,
            markeredgecolor="white",
            markeredgewidth=0.8,
            color=color,
            linestyle=linestyle,
            linewidth=2.0,
            label=label,
        )

    max_difference = max(differences, default=0)
    axis.axhline(0, color="#94A3B8", linewidth=0.9, zorder=0)
    axis.set(
        xlabel=x_label,
        ylabel="Additional matches vs SNH-SB\n(courses)",
        title=title,
        ylim=(-0.5, max(1, max_difference) + 0.5),
    )
    axis.yaxis.set_major_locator(MaxNLocator(integer=True))
    axis.legend(frameon=False, loc="upper left", fontsize=8)
    _style_plot_axis(axis)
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


def _style_plot_axis(axis) -> None:
    axis.set_axisbelow(True)
    axis.grid(axis="y", color="#E5E7EB", linewidth=0.8)
    axis.spines["top"].set_visible(False)
    axis.spines["right"].set_visible(False)
    for spine in ("left", "bottom"):
        axis.spines[spine].set_color("#CBD5E1")
    axis.tick_params(colors="#334155")
