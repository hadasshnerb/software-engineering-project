"""Run a three-course example induced from the processed Ariel dataset."""

import json
from pathlib import Path

from src.algorithms import (
    Algorithm1Matcher,
    BaselineMatcher,
    ILPMatcher,
    ParticipationMatcher,
)
from src.ariel_data import ArielDataLoader
from src.models import AllocationInstance
from src.validator import MatchingValidator


_DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "processed"
_SLOT = "Sem_B|Tuesday|12:00"
_COURSE_CODES = ("7015721-05", "7020211-01", "7023121-03")
_ROOM_IDS = ("51.4.55", "53.3.52", "58.2.12")


def _build_sample() -> AllocationInstance:
    full_instance = ArielDataLoader().load(
        _DATA_DIR / "courses.csv",
        _DATA_DIR / "rooms.csv",
    )
    selected_agents = []
    for course_code in _COURSE_CODES:
        matching_agents = [
            agent
            for agent in full_instance.agents
            if agent.startswith(f"{course_code}@")
            and any(
                edge.agent_id == agent
                and edge.resource_id.endswith(f"@{_SLOT}")
                for edge in full_instance.edges
            )
        ]
        if len(matching_agents) != 1:
            raise ValueError(
                f"Expected exactly one {course_code} meeting at {_SLOT}; "
                f"found {len(matching_agents)}"
            )
        selected_agents.append(matching_agents[0])

    selected_resources = tuple(f"{room_id}@{_SLOT}" for room_id in _ROOM_IDS)
    if not set(selected_resources).issubset(full_instance.resources):
        raise ValueError("A sample room-time resource is missing from Ariel data")

    agents = tuple(selected_agents)
    agent_set = set(agents)
    resource_set = set(selected_resources)
    edges = tuple(
        edge
        for edge in full_instance.edges
        if edge.agent_id in agent_set and edge.resource_id in resource_set
    )
    return AllocationInstance(agents, selected_resources, edges)


def _compact_assignments(
    assignments: dict[str, str],
) -> dict[str, str]:
    return {
        agent.split("@", 1)[0]: resource.split("@", 1)[0]
        for agent, resource in sorted(assignments.items())
    }


def run_example() -> dict[str, object]:
    instance = _build_sample()
    budget = 1
    validator = MatchingValidator()
    baseline = BaselineMatcher().solve(instance)
    algorithm1 = Algorithm1Matcher().solve(instance, budget=budget)
    participation_matcher = ParticipationMatcher()
    snh_wb = participation_matcher.solve(
        instance, budget=budget, guarantee="SNH-WB"
    )
    wnh_wb = participation_matcher.solve(
        instance, budget=budget, guarantee="WNH-WB"
    )
    ilp = ILPMatcher().solve(instance, budget=budget)

    validator.validate_baseline(instance, baseline)
    validator.validate_algorithm1(
        instance,
        algorithm1.assignments,
        algorithm1.recommendations,
        budget=budget,
    )
    validator.validate_participation_solution(
        instance,
        snh_wb.assignments,
        snh_wb.recommendations,
        budget=budget,
        budget_mode="size",
        guarantee="SNH-WB",
    )
    validator.validate_participation_solution(
        instance,
        wnh_wb.assignments,
        wnh_wb.recommendations,
        budget=budget,
        budget_mode="size",
        guarantee="WNH-WB",
    )
    validator.validate_ilp(instance, ilp, budget=budget)

    if len(instance.agents) != 3 or len(instance.resources) != 3:
        raise AssertionError("The Ariel sample must contain three courses and rooms")
    if (
        len(baseline) != 2
        or len(algorithm1.assignments) != 3
        or len(snh_wb.assignments) != 3
        or len(wnh_wb.assignments) != 3
        or len(ilp) != 3
    ):
        raise AssertionError("Unexpected matching sizes in the Ariel sample")

    return {
        "source": "data/processed/courses.csv and data/processed/rooms.csv",
        "slot": _SLOT.replace("|", ", "),
        "course_codes": list(_COURSE_CODES),
        "room_ids": list(_ROOM_IDS),
        "relaxation_budget": budget,
        "baseline": _compact_assignments(baseline),
        "algorithm1_recommendations": [
            (agent.split("@", 1)[0], resource.split("@", 1)[0])
            for agent, resource in algorithm1.recommendations
        ],
        "algorithm1_assignments": _compact_assignments(algorithm1.assignments),
        "snh_wb_recommendations": [
            (agent.split("@", 1)[0], resource.split("@", 1)[0])
            for agent, resource in snh_wb.recommendations
        ],
        "snh_wb_assignments": _compact_assignments(snh_wb.assignments),
        "wnh_wb_recommendations": [
            (agent.split("@", 1)[0], resource.split("@", 1)[0])
            for agent, resource in wnh_wb.recommendations
        ],
        "wnh_wb_assignments": _compact_assignments(wnh_wb.assignments),
        "ilp_assignments": _compact_assignments(ilp),
        "validation": "passed",
    }


if __name__ == "__main__":
    print(json.dumps(run_example(), indent=2))
