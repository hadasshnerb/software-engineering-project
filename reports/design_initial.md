# Design and Initial Version

<p class="subtitle">Software Engineering Project · Hadas Raviv and Shaked Horesh · 2026–2027</p>

## Problem and paper

Course scheduling is modeled as a one-to-one allocation problem: course meetings request room-time resources, while room capacity restricts which assignments are acceptable. The project adapts **Algorithm 1 (SNH-SB)** from Trabelsi et al., *Facilitating Matches on Allocation Platforms*. The facilitator recommends selected relaxations; a matching is then computed using the original and recommended edges. SNH-SB aims to avoid harming agents who were guaranteed a match and to guarantee a match to agents asked to relax.

## Allocation model

- \(X\): one agent per row in the course-meeting file.
- \(Y\): room × observed (period, weekday, start-time) combinations.
- \(E\): hard-compatible course/resource pairs.
- \(E_R\): acceptable capacity compromises, each with a discomfort \(\rho(e)\).
- \(\hat E \subseteq E_R\): recommendations selected under size budget \(\beta\).

For enrollment \(n>0\) and room capacity \(c\), an exact time match is hard if \(n \le c \le 1.35n\). A compromise is allowed if \(0.75n \le c \le 2n\), outside the hard range. Its cost is \(\max(1,\lceil10(n-c)/n\rceil)\) if the room is undersized, or \(\max(1,\lceil10(c-1.35n)/n\rceil)\) if oversized. Outside the compromise range there is no edge. Zero-enrollment courses have zero capacity discomfort. Because the course file has no preferred building, location penalties are not modeled.

The allocation objective is maximum cardinality, with at most one assignment per course and per room-time resource. In the budget experiment, \(\beta\) counts recommendations; it is not the sum of \(\rho\).

## Ariel data mapping

The current inputs contain 235 course meetings and 82 rooms. There are 110 distinct observed time slots and therefore 9,020 room-time resources. The current graph has 3,820 hard and 6,039 relaxable edges. Twelve schedule rows were previously missing day/time values; they were filled reproducibly, and the current CSV has no missing schedule fields.

Every listed room is assumed available at every observed course time because the room inventory has no availability calendar. The resource key uses period, weekday, and start time; end time is validated but partial overlaps at different start times are not modeled. Demand experiments repeat existing meeting templates, rather than inventing new schedules.

<div class="page-break"></div>

## Component design

<div class="flow">
  <div class="node">Ariel course &amp; room CSVs</div><div class="arrow">→</div>
  <div class="node">Loader and graph validation</div><div class="arrow">→</div>
  <div class="node">Allocation instance<br/>X, Y, E, E<sub>R</sub>, ρ</div>
</div>
<div class="flow">
  <div class="node">Baseline matching</div><div class="arrow">→</div>
  <div class="node">SNH-SB recommendation + matching</div><div class="arrow">→</div>
  <div class="node">Budgeted ILP</div><div class="arrow">→</div>
  <div class="node">Independent validation, CSVs, figures</div>
</div>

The code separates input preparation (`src/ariel_data.py`), shared data models (`src/models.py`), the three solvers (`src/algorithms/`), validation (`src/validator.py`), and the end-to-end runner (`src/pipeline.py`).

## Methods

1. **Baseline:** maximum bipartite matching on \(E\) only.
2. **Algorithm 1 (SNH-SB):** a weighted matching selects relaxation recommendations; an ordinary maximum matching then runs on \(E\cup\hat E\). The adapter follows the paper's weighted-matching/dummy-agent principle while using Ariel's explicit per-edge costs.
3. **ILP:** binary edge variables maximize matched courses, with one-to-one assignment constraints and the same size budget. It does not impose SNH-SB participation guarantees and is treated as an upper-bound comparison.

## Small example from the Ariel data

The runnable example loads `courses.csv` and `rooms.csv`, then takes the induced subgraph for three real meetings and three rooms at Sem_B, Tuesday, 12:00. These are the data's actual edges, not hand-authored compatibility assumptions.

| Course | Enrollment | Room | Capacity | Edge |
|---|---:|---|---:|---|
| 7015721-05 | 32 | 51.4.55 | 35 | Hard |
| 7015721-05 | 32 | 53.3.52 | 46 | Relaxable, \(\rho=1\) |
| 7020211-01 | 56 | 53.3.52 | 46 | Relaxable, \(\rho=2\) |
| 7020211-01 | 56 | 58.2.12 | 68 | Hard |
| 7023121-03 | 23 | 51.4.55 | 35 | Relaxable, \(\rho=2\) |
| 7023121-03 | 23 | 53.3.52 | 46 | Relaxable, \(\rho=7\) |

At \(\beta=1\), Baseline assigns two meetings. SNH-SB recommends (7023121-03, 53.3.52) and assigns all three; the ILP also assigns all three. Run it with `python3 -m examples.small_example`; the script loads the processed files and validates every result.

<div class="page-break"></div>

## Initial correctness checks

The automated suite has **19 tests**. It checks solver behavior, room uniqueness, allowed-edge membership, relaxation budgets, and Baseline ≤ SNH-SB ≤ ILP on experimental instances. It also checks the SNH-SB guarantee conditions on all 729 edge topologies for two agents and three resources, including every subset of each returned recommendation set.

| Edge case | Check |
|---|---|
| Empty agent or resource side | All methods return an empty matching |
| No feasible edges | No course is assigned |
| Zero budget | No relaxations are recommended/selected |
| Resource shortage | Matching bounds and one-to-one constraints remain valid |
| Three-course Ariel sample | Baseline = 2; SNH-SB = ILP = 3 |

## Scope and known simplifications

The model is intentionally Ariel-only. Time overlaps with different start times, room availability, building preferences, and institutional validation of capacity penalties are outside scope. The demand generator is deterministic for a fixed seed but creates synthetic load by repeating existing course templates.

## References

1. Trabelsi, Y., Adiga, A., Aumann, Y., Kraus, S., & Ravi, S. S. “Facilitating Matches on Allocation Platforms.” arXiv:2508.18325, 2025.
2. Authors' source repository: <https://github.com/yohayt/Facilitating-Matches-on-Allocation-Platforms>.
3. Ariel University schedule and room inventory supplied as project data: `data/processed/courses.csv`, `data/processed/rooms.csv`.
