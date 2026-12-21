"""Run a real Ariel-data example that separates the allocation methods."""

import csv
from dataclasses import replace
from pathlib import Path

from src.algorithms import (
    Algorithm1Matcher,
    BaselineMatcher,
    ILPMatcher,
)
from src.ariel_data import ArielDataLoader
from src.models import AllocationInstance
from src.validator import MatchingValidator


_DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "processed"
_SLOT = ("Sem_B", "Tuesday", "12:00")
_COURSE_CODES = (
    "7015721-05",
    "7029210-01",
    "7029221-02",
    "7064210-01",
    "7092910-01",
)
_COURSE_LABELS = {
    "7015721-05": "databases",
    "7029210-01": "software engineer",
    "7029221-02": "data structures",
    "7064210-01": "ml and dl",
    "7092910-01": "networks",
}
_ROOM_IDS = ("60.3.12", "20.2.10", "01.2.01", "09.3.06", "58.1.3")
_BUDGET = 3
_EDGE_COST = 1.0


def _build_sample() -> tuple[AllocationInstance, dict[str, int], dict[str, int]]:
    courses_path = _DATA_DIR / "courses.csv"
    rooms_path = _DATA_DIR / "rooms.csv"
    full_instance = ArielDataLoader().load(courses_path, rooms_path)

    source_ids: dict[str, str] = {}
    enrollments: dict[str, int] = {}
    with courses_path.open(newline="", encoding="utf-8-sig") as file:
        for line_number, row in enumerate(csv.DictReader(file), start=2):
            course_code = row["code"].strip()
            slot = (
                row["period"].strip(),
                row["weekday"].strip(),
                row["start_time"].strip(),
            )
            if course_code not in _COURSE_CODES or slot != _SLOT:
                continue
            if course_code in source_ids:
                raise ValueError(
                    f"Expected one {course_code} meeting at {_SLOT}; found multiple"
                )
            source_ids[course_code] = f"{course_code}@{line_number}"
            enrollments[course_code] = int(row["planned_registered_students"])

    if set(source_ids) != set(_COURSE_CODES):
        missing = sorted(set(_COURSE_CODES) - set(source_ids))
        raise ValueError(
            f"Sample courses are missing from the Ariel schedule: {missing}"
        )

    agents = tuple(source_ids[course_code] for course_code in _COURSE_CODES)
    selected_resources = tuple(f"{room_id}@{'|'.join(_SLOT)}" for room_id in _ROOM_IDS)
    if not set(selected_resources).issubset(full_instance.resources):
        raise ValueError("A sample room-time resource is missing from Ariel data")

    agent_set = set(agents)
    resource_set = set(selected_resources)
    # The example gives every relaxable edge the same cost to keep it simple.
    edges = tuple(
        replace(edge, relaxation_cost=_EDGE_COST)
        if edge.status == "relaxable"
        else edge
        for edge in full_instance.edges
        if edge.agent_id in agent_set and edge.resource_id in resource_set
    )

    capacities: dict[str, int] = {}
    with rooms_path.open(newline="", encoding="utf-8-sig") as file:
        for row in csv.DictReader(file):
            room_id = ".".join(
                row[column].strip() for column in ("Building", "Floor", "Room")
            ).replace("-", ".")
            if room_id in _ROOM_IDS:
                capacities[room_id] = int(float(row["Capacity"]))
    if set(capacities) != set(_ROOM_IDS):
        missing_rooms = sorted(set(_ROOM_IDS) - set(capacities))
        raise ValueError(
            f"Sample rooms are missing from the room inventory: {missing_rooms}"
        )

    return (
        AllocationInstance(agents, selected_resources, edges),
        enrollments,
        capacities,
    )


def _compact_assignments(
    assignments: dict[str, str],
) -> dict[str, str]:
    return {
        agent.split("@", 1)[0]: resource.split("@", 1)[0]
        for agent, resource in sorted(assignments.items())
    }


def _compact_options(
    instance: AllocationInstance,
) -> dict[str, list[tuple[str, str, float | None]]]:
    options = {course_code: [] for course_code in _COURSE_CODES}
    for edge in instance.edges:
        course_code = edge.agent_id.split("@", 1)[0]
        room_id = edge.resource_id.split("@", 1)[0]
        status = "hard" if edge.status == "compatible" else "relaxable"
        options[course_code].append(
            (room_id, status, edge.relaxation_cost)
        )
    for course_options in options.values():
        course_options.sort(key=lambda option: _ROOM_IDS.index(option[0]))
    return options


def _print_example(result: dict[str, object]) -> None:
    course_codes = result["course_codes"]
    options = result["course_options"]
    enrollments = result["course_enrollments"]
    capacities = result["room_capacities"]
    budget = result["relaxation_budget"]
    baseline = result["baseline"]
    recommendations = result["algorithm1_recommendations"]
    algorithm1 = result["algorithm1_assignments"]
    ilp = result["ilp_assignments"]
    total_courses = len(course_codes)

    print("Small Ariel allocation example")
    print(f"Time slot: {', '.join(result['slot'])}")
    print(f"Relaxation budget: {budget} relaxable edges")
    print(f"Each relaxable edge costs {_EDGE_COST:g} budget unit.")
    print("Courses, planned enrollment, and eligible rooms:")
    for course_code in course_codes:
        print(
            f"  {course_code} | {_COURSE_LABELS[course_code]} "
            f"({enrollments[course_code]} students)"
        )
        for room_id, status, cost in options[course_code]:
            cost_text = f", cost {cost:g}" if cost is not None else ""
            print(
                f"    {room_id}: {capacities[room_id]} seats, "
                f"{status}{cost_text}"
            )
    print("Room capacities:")
    for room_id in _ROOM_IDS:
        print(f"  {room_id}: {capacities[room_id]} seats")

    print("Results:")
    print(
        f"  Baseline ({len(baseline)}/{total_courses} assigned): "
        f"{_format_assignments(baseline)}; "
        f"Unassigned: {_format_unassigned(baseline)}"
    )
    print(
        f"  Algorithm 1 (SNH-SB, {len(algorithm1)}/{total_courses} assigned, "
        f"{result['algorithm1_relaxations']}/{budget} budget):"
    )
    print(
        "    Recommendation: "
        + _format_pairs(recommendations, options)
    )
    print(f"    Assignments: {_format_assignments(algorithm1)}")
    print(f"    Unassigned: {_format_unassigned(algorithm1)}")
    print(
        f"  ILP (linear programming, {len(ilp)}/{total_courses} assigned, "
        f"{result['ilp_relaxations']}/{budget} budget):"
    )
    print(f"    Assignments: {_format_assignments(ilp)}")
    print(f"    Unassigned: {_format_unassigned(ilp)}")


def _format_assignments(assignments: dict[str, str]) -> str:
    return "; ".join(
        f"{course_code} -> {room_id}"
        for course_code, room_id in sorted(assignments.items())
    )


def _format_unassigned(assignments: dict[str, str]) -> str:
    assigned_courses = set(assignments)
    return ", ".join(
        f"{_COURSE_LABELS[course_code]} ({course_code})"
        for course_code in _COURSE_CODES
        if course_code not in assigned_courses
    ) or "None"


def _format_pairs(
    pairs: list[tuple[str, str]],
    options: dict[str, list[tuple[str, str, float | None]]],
) -> str:
    formatted = []
    for course_code, room_id in pairs:
        cost = next(
            cost
            for option_room, _, cost in options[course_code]
            if option_room == room_id
        )
        cost_text = f" (cost {cost:g})" if cost is not None else ""
        formatted.append(f"{course_code} -> {room_id}{cost_text}")
    return "; ".join(formatted)


def _save_example_graph(result: dict[str, object], path: Path) -> None:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    course_codes = result["course_codes"]
    enrollments = result["course_enrollments"]
    capacities = result["room_capacities"]
    course_y = {
        course_code: len(_COURSE_CODES) - index - 1
        for index, course_code in enumerate(_COURSE_CODES)
    }
    room_y = {
        "20.2.10": 4,
        "58.1.3": 3,
        "09.3.06": 2,
        "60.3.12": 1,
        "01.2.01": 0,
    }
    assignment_color = "#B42318"
    recommendation_color = "#2563A6"

    figure, axis = plt.subplots(figsize=(13, 8))
    for course_code, room_id, is_recommendation, cost in _relevant_graph_edges(
        result
    ):
        color = recommendation_color if is_recommendation else assignment_color
        axis.plot(
            (0.12, 0.88),
            (course_y[course_code], room_y[room_id]),
            color=color,
            linewidth=2.6,
            solid_capstyle="round",
            zorder=1,
        )
        if is_recommendation and cost is not None:
            axis.text(
                0.50,
                (course_y[course_code] + room_y[room_id]) / 2 + 0.08,
                f"{cost:g}",
                ha="center",
                va="center",
                color=recommendation_color,
                fontsize=9,
                fontweight="bold",
                bbox={"facecolor": "white", "edgecolor": "none", "pad": 1.5},
                zorder=2,
            )

    for course_code in course_codes:
        y_value = course_y[course_code]
        axis.scatter(
            0.12,
            y_value,
            s=1900,
            color="#E8EEF5",
            edgecolors="#334155",
            linewidths=1.5,
            zorder=2,
        )
        axis.text(
            0.12,
            y_value,
            f"{enrollments[course_code]}\nstudents",
            ha="center",
            va="center",
            fontsize=7,
            fontweight="bold",
            zorder=3,
        )
        axis.text(
            -0.05,
            y_value,
            f"{course_code} | {_COURSE_LABELS[course_code]}",
            ha="right",
            va="center",
            fontsize=7.5,
            fontweight="bold",
            zorder=3,
        )

    for room_id, y_value in room_y.items():
        axis.scatter(
            0.88,
            y_value,
            s=1900,
            color="#F1F5F9",
            edgecolors="#334155",
            linewidths=1.5,
            zorder=2,
        )
        axis.text(
            0.88,
            y_value,
            f"{capacities[room_id]}\nseats",
            ha="center",
            va="center",
            fontsize=7,
            fontweight="bold",
            zorder=3,
        )
        axis.text(
            1.04,
            y_value,
            room_id,
            ha="left",
            va="center",
            fontsize=8,
            fontweight="bold",
            zorder=3,
        )

    axis.text(
        0.12,
        4.48,
        "Courses / enrollment",
        ha="center",
        fontsize=11,
        fontweight="bold",
    )
    axis.text(
        0.88,
        4.48,
        "Rooms / capacity",
        ha="center",
        fontsize=11,
        fontweight="bold",
    )
    axis.set_xlim(-0.82, 1.5)
    axis.set_ylim(-0.55, 4.72)
    axis.axis("off")
    axis.set_title(
        "Real Ariel course-to-room assignments\n"
        f"Time: {', '.join(result['slot'])}\n"
        f"Budget: {_BUDGET} edge relaxations; each relaxed edge costs {_EDGE_COST:g}\n"
        "Only selected and recommended edges are shown",
        pad=18,
        fontsize=15,
    )

    baseline = result["baseline"]
    algorithm1 = result["algorithm1_assignments"]
    ilp = result["ilp_assignments"]
    figure.text(
        0.06,
        0.205,
        f"Baseline ({len(baseline)}/5): {_format_assignments(baseline)}; "
        f"Unassigned: {_format_unassigned(baseline)}",
        fontsize=9,
    )
    figure.text(
        0.06,
        0.145,
        f"Algorithm 1 (SNH-SB, {len(algorithm1)}/5, "
        f"{result['algorithm1_relaxations']}/{_BUDGET} budget): "
        f"{_format_assignments(algorithm1)}; "
        f"Unassigned: {_format_unassigned(algorithm1)}",
        fontsize=9,
    )
    figure.text(
        0.06,
        0.085,
        f"ILP ({len(ilp)}/5, {result['ilp_relaxations']}/{_BUDGET} budget): "
        f"{_format_assignments(ilp)}; "
        f"Unassigned: {_format_unassigned(ilp)}",
        fontsize=9,
    )
    figure.subplots_adjust(top=0.82, bottom=0.29)
    path.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(path, dpi=220, bbox_inches="tight")
    plt.close(figure)


def _relevant_graph_edges(
    result: dict[str, object],
) -> tuple[tuple[str, str, bool, float | None], ...]:
    assignment_pairs = {
        (course_code, room_id)
        for key in ("baseline", "algorithm1_assignments", "ilp_assignments")
        for course_code, room_id in result[key].items()
    }
    recommendation_pairs = set(result["algorithm1_recommendations"])
    relevant_pairs = assignment_pairs | recommendation_pairs
    edge_costs = {
        (course_code, room_id): cost
        for course_code, options in result["course_options"].items()
        for room_id, _, cost in options
    }
    return tuple(
        (
            course_code,
            room_id,
            (course_code, room_id) in recommendation_pairs,
            edge_costs[(course_code, room_id)],
        )
        for course_code in _COURSE_CODES
        for room_id in _ROOM_IDS
        if (course_code, room_id) in relevant_pairs
    )


def run_example() -> dict[str, object]:
    instance, enrollments, capacities = _build_sample()
    budget = _BUDGET
    validator = MatchingValidator()
    baseline = BaselineMatcher().solve(instance)
    algorithm1 = Algorithm1Matcher().solve(instance, budget=budget)
    ilp = ILPMatcher().solve(instance, budget=budget)

    validator.validate_baseline(instance, baseline)
    validator.validate_algorithm1(
        instance,
        algorithm1.assignments,
        algorithm1.recommendations,
        budget=budget,
    )
    validator.validate_ilp(instance, ilp, budget=budget)

    if len(instance.agents) != 5 or len(instance.resources) != 5:
        raise AssertionError("The sample must contain five courses and rooms")
    if (
        len(baseline) != 3
        or len(algorithm1.assignments) != 4
        or len(ilp) != 5
        or len(algorithm1.recommendations) > budget
    ):
        raise AssertionError("Unexpected matching sizes in the illustrative sample")

    relaxable_pairs = {
        (edge.agent_id, edge.resource_id)
        for edge in instance.relaxable_edges
    }
    ilp_relaxations = sum(
        (agent, room) in relaxable_pairs for agent, room in ilp.items()
    )
    return {
        "slot": _SLOT,
        "course_codes": list(_COURSE_CODES),
        "course_enrollments": enrollments,
        "room_capacities": capacities,
        "course_options": _compact_options(instance),
        "relaxation_budget": budget,
        "baseline": _compact_assignments(baseline),
        "algorithm1_recommendations": [
            (agent.split("@", 1)[0], resource.split("@", 1)[0])
            for agent, resource in algorithm1.recommendations
        ],
        "algorithm1_assignments": _compact_assignments(algorithm1.assignments),
        "ilp_assignments": _compact_assignments(ilp),
        "algorithm1_relaxations": len(algorithm1.recommendations),
        "ilp_relaxations": ilp_relaxations,
        "validation": "passed",
    }


if __name__ == "__main__":
    example = run_example()
    _print_example(example)
    graph_path = (
        Path(__file__).resolve().parents[1]
        / "outputs"
        / "experiments"
        / "small_example_graph.png"
    )
    _save_example_graph(example, graph_path)
    print(
        f"Graph saved to: "
        f"{graph_path.relative_to(Path(__file__).resolve().parents[1])}"
    )
