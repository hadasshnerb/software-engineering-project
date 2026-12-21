"""Partial-compliance experiment: what happens if only some agents relax.

This follows the paper's Figure 4. Each method first recommends relaxations as
if everyone agrees. A random part of the approached agents then complies, and
the platform computes a new maximum matching from the hard edges and the
relaxations that were really made.
"""

from collections.abc import Sequence
from random import Random

from src.algorithms.baseline import BaselineMatcher
from src.algorithms.participation import guaranteed_agents
from src.models import AllocationEdge, AllocationInstance


Pair = tuple[str, str]


def draw_compliant(
    recommendations: Sequence[Pair], rate: float, seed: int
) -> tuple[Pair, ...]:
    """Choose round(rate * n) recommendations at random.

    For one seed the draws are nested: agents who comply at a low rate also
    comply at every higher rate.
    """
    if not 0 <= rate <= 1:
        raise ValueError("Compliance rate must be between 0 and 1")
    order = sorted(recommendations)
    Random(seed).shuffle(order)
    return tuple(order[: int(rate * len(order) + 0.5)])


def evaluate_compliance(
    instance: AllocationInstance,
    compliant: Sequence[Pair],
    guaranteed_before: set[str],
) -> dict[str, int]:
    """Rematch after partial compliance and count broken promises.

    An agent is guaranteed when every maximum matching includes it.
    ``unprotected_relaxers`` agreed to relax but are not guaranteed a room.
    ``harmed_agents`` were guaranteed before the relaxations and no longer are.
    """
    pairs = (*instance.compatible_edges, *compliant)
    expanded = AllocationInstance(
        instance.agents,
        instance.resources,
        tuple(AllocationEdge(*pair, "compatible") for pair in pairs),
    )
    guaranteed_after = guaranteed_agents(
        instance.agents, instance.resources, set(pairs)
    )
    return {
        "matches": len(BaselineMatcher().solve(expanded)),
        "unprotected_relaxers": len(
            {agent for agent, _ in compliant} - guaranteed_after
        ),
        "harmed_agents": len(guaranteed_before - guaranteed_after),
    }
