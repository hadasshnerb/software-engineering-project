"""Integer-programming maximum matching with a relaxation budget."""

from math import inf, isfinite

import numpy as np
from scipy.optimize import Bounds, LinearConstraint, milp
from scipy.sparse import coo_matrix

from src.models import AllocationInstance


class ILPMatcher:
    """Solve the budgeted matching problem as a binary integer program."""

    def solve(
        self,
        instance: AllocationInstance,
        budget: float,
        budget_mode: str = "size",
    ) -> dict[str, str]:
        if not isfinite(budget) or budget < 0:
            raise ValueError("Relaxation budget must be non-negative")
        if budget_mode not in {"size", "discomfort"}:
            raise ValueError(f"Unsupported relaxation budget mode: {budget_mode!r}")
        if budget_mode == "size" and not float(budget).is_integer():
            raise ValueError("A size budget must be an integer")

        edge_count = len(instance.edges)
        if edge_count == 0:
            return {}

        agent_index = {agent: index for index, agent in enumerate(instance.agents)}
        resource_index = {
            resource: len(agent_index) + index
            for index, resource in enumerate(instance.resources)
        }
        row_indices: list[int] = []
        column_indices: list[int] = []
        values: list[float] = []

        for column, edge in enumerate(instance.edges):
            row_indices.extend(
                (agent_index[edge.agent_id], resource_index[edge.resource_id])
            )
            column_indices.extend((column, column))
            values.extend((1.0, 1.0))
            if edge.status == "relaxable":
                row_indices.append(len(agent_index) + len(resource_index))
                column_indices.append(column)
                values.append(
                    1.0
                    if budget_mode == "size"
                    else float(edge.relaxation_cost)
                )

        constraints = coo_matrix(
            (values, (row_indices, column_indices)),
            shape=(
                len(agent_index) + len(resource_index) + 1,
                edge_count,
            ),
        ).tocsr()
        upper_bounds = np.ones(
            len(agent_index) + len(resource_index) + 1, dtype=float
        )
        upper_bounds[-1] = budget
        result = milp(
            c=-np.ones(edge_count, dtype=float),
            integrality=np.ones(edge_count, dtype=np.int8),
            bounds=Bounds(np.zeros(edge_count), np.ones(edge_count)),
            constraints=LinearConstraint(
                constraints,
                np.full(len(upper_bounds), -inf),
                upper_bounds,
            ),
            options={"disp": False},
        )
        if not result.success or result.x is None:
            raise RuntimeError(f"ILP matching failed: {result.message}")

        matching = {
            edge.agent_id: edge.resource_id
            for edge, selected in zip(instance.edges, result.x)
            if selected > 0.5
        }
        return matching
