"""End-to-end Ariel course allocation experiments and report generation."""

import csv
import logging
from pathlib import Path
from time import perf_counter

from src.algorithms import Algorithm1Matcher, BaselineMatcher, ILPMatcher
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
        ilp_matching = ilp_matcher.solve(original, budget)
        ilp_runtime = perf_counter() - started
        validator.validate_ilp(original, ilp_matching, budget)
        algorithm1_count = len(algorithm1_solution.assignments)
        ilp_count = len(ilp_matching)
        _validate_ordering(baseline_count, algorithm1_count, ilp_count)
        budget_rows.append(
            _result_row(
                original,
                baseline_count,
                algorithm1_count,
                ilp_count,
                budget,
                algorithm1_relaxations=len(algorithm1_solution.recommendations),
                experiment="budget",
                baseline_runtime=baseline_runtime,
                algorithm1_runtime=algorithm1_runtime,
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
        ilp_matching = ilp_matcher.solve(instance, budget)
        ilp_runtime = perf_counter() - started
        validator.validate_ilp(instance, ilp_matching, budget)
        algorithm1_count = len(algorithm1_solution.assignments)
        ilp_count = len(ilp_matching)
        _validate_ordering(baseline_count, algorithm1_count, ilp_count)
        demand_rows.append(
            _result_row(
                instance,
                baseline_count,
                algorithm1_count,
                ilp_count,
                budget,
                algorithm1_relaxations=len(algorithm1_solution.recommendations),
                experiment="demand",
                demand_load=demand_load,
                baseline_runtime=baseline_runtime,
                algorithm1_runtime=algorithm1_runtime,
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


def _validate_ordering(baseline: int, algorithm1: int, ilp: int) -> None:
    if not baseline <= algorithm1 <= ilp:
        raise ValueError(
            "Allocation invariant failed: expected Baseline <= "
            f"Algorithm 1 <= ILP, got {baseline}, {algorithm1}, {ilp}"
        )


def _result_row(
    instance: AllocationInstance,
    baseline: int,
    algorithm1: int,
    ilp: int,
    budget: int,
    algorithm1_relaxations: int,
    experiment: str,
    demand_load: float | None = None,
    baseline_runtime: float = 0.0,
    algorithm1_runtime: float = 0.0,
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
        "ilp_matches": ilp,
        "baseline_percent": _percentage(baseline, agent_count),
        "algorithm1_percent": _percentage(algorithm1, agent_count),
        "ilp_percent": _percentage(ilp, agent_count),
        "algorithm1_relaxations": algorithm1_relaxations,
        "baseline_runtime_seconds": baseline_runtime,
        "algorithm1_runtime_seconds": algorithm1_runtime,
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
) -> tuple[Path, Path]:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    methods = (
        ("baseline_percent", "Baseline", "#526D82", "o", "--"),
        ("algorithm1_percent", "Algorithm 1 (SNH-SB)", "#E07A5F", "s", "-"),
        ("ilp_percent", "ILP", "#2A9D8F", "^", "-."),
    )
    budget_figure, budget_axis = plt.subplots(figsize=(8.0, 5.2))
    for column, label, color, marker, linestyle in methods:
        budget_axis.plot(
            [row["budget_beta"] for row in budget_rows],
            [row[column] for row in budget_rows],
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
    budget_axis.set(
        xlabel="Relaxation budget, β",
        ylabel="Matched courses (%)",
        ylim=(0, 100),
        title="Course allocation by relaxation budget",
    )
    _style_plot_axis(budget_axis)
    budget_axis.legend(frameon=False, loc="lower left", fontsize=10)
    budget_figure.tight_layout()
    budget_path = output_dir / "figure1.png"
    budget_figure.savefig(budget_path, dpi=300, bbox_inches="tight")
    plt.close(budget_figure)

    demand_figure, demand_axis = plt.subplots(figsize=(8.0, 5.2))
    for column, label, color, marker, linestyle in methods:
        demand_axis.plot(
            [row["demand_load"] for row in demand_rows],
            [row[column] for row in demand_rows],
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
    demand_axis.set(
        xlabel="System demand load (courses / room-time slots)",
        ylabel="Matched courses (%)",
        ylim=(0, 100),
        title="Course allocation by system demand load",
    )
    _style_plot_axis(demand_axis)
    demand_axis.legend(frameon=False, loc="lower left", fontsize=10)
    demand_figure.tight_layout()
    demand_path = output_dir / "figure2.png"
    demand_figure.savefig(demand_path, dpi=300, bbox_inches="tight")
    plt.close(demand_figure)
    return budget_path, demand_path


def _style_plot_axis(axis) -> None:
    axis.set_axisbelow(True)
    axis.grid(axis="y", color="#E5E7EB", linewidth=0.9)
    axis.spines["top"].set_visible(False)
    axis.spines["right"].set_visible(False)
    for spine in ("left", "bottom"):
        axis.spines[spine].set_color("#CBD5E1")
    axis.tick_params(colors="#334155")
