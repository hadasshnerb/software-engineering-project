# Facilitating Matches on Allocation Platforms

A Python project for comparing course-to-classroom allocation methods on the Ariel University schedule. It includes all three one-to-one participation-guarantee methods from the paper (**SNH-SB**, **SNH-WB**, and **WNH-WB**), a no-relaxation baseline, and a budget-constrained **ILP upper bound**.

## Requirements

- Python 3.10 or later
- Install dependencies with `python3 -m pip install -r requirements.txt`.

## Run

Run the complete Ariel dataset pipeline from the repository root:

```bash
python3 run_all.py
```

The pipeline constructs the graph, checks each solution, runs budget and demand-load experiments, and saves:

* `budget_experiment.csv` and `demand_experiment.csv` — method scores, relaxation counts, runtimes, and graph counts.
* `figure1.png` and `figure2.png` — allocation-rate comparisons for all five methods over budget and demand, each with a short explanation below the chart.
* `figure3.png` and `figure4.png` — separate budget and demand comparisons showing additional matches from SNH-WB, WNH-WB, and ILP relative to SNH-SB, each with an explanation below the chart.

Outputs are written to `outputs/experiments/` by default. Override the Ariel input files, output folder, or demand sampling seed with `--courses`, `--rooms`, `--output-dir`, and `--seed`.

The budget experiment uses the requested size budgets \(\beta \in \{0,5,10,15,20,25,30,35\}\). Here \(\beta\) is the maximum number of relaxable edges recommended by each paper method (and the maximum number of relaxed assignments selected by the ILP); it is a count, not a sum of discomfort costs. The demand-load experiment uses the largest size budget for each generated demand.
The seed is 42 by default. Budget/demand settings and generated sizes are recorded per setting in the CSVs; the seed and runtime-measurement scope are documented here. The command prints a short run summary to the terminal.

Run a small three-course example sampled from the processed Ariel data separately:

```bash
python3 -m data.small_example
```

It uses three real course meetings and three real rooms at the same time slot, retaining the actual compatibility and discomfort edges from the Ariel graph. It prints and validates all three paper methods, the Baseline, and the ILP assignments.

## Ariel data and graph

The active inputs are `data/processed/courses.csv` and `data/processed/rooms.csv`. The original university schedule PDF is retained at `data/raw_data/dataset.pdf`.

| File | Exact columns | Rows |
|---|---|---:|
| `courses.csv` | `code,name,planned_registered_students,period,weekday,start_time,end_time,preferred_buildings` | 235 |
| `rooms.csv` | `Building,Floor,Room,Capacity` | 82 |

Twelve course rows were missing their day and times. The data-preparation step fills them reproducibly (seed 42), using Sunday–Thursday and class times ending by 20:00; it also normalizes times to `HH:MM`. Each course row is an agent. A resource is `(room, period, weekday, start_time)`. Since the room file has no availability calendar, every listed room is treated as available at every observed course time. Partial overlaps with different start times are not modeled.

`preferred_buildings` is an optional semicolon-separated list of building codes from `rooms.csv` (for example, `58;51`); listed buildings are equally preferred. A blank value is neutral and adds no preference constraint. A hard edge requires an exact period/day/start-time match, capacity \(n \le c \le 1.35n\), and (when specified) one of the preferred buildings. An edge in another building is relaxable, with an added discomfort of 1, provided the capacity is within the existing relaxable range \(0.75n \le c \le 2n\). Capacity discomfort is \(\max(1,\lceil 10(n-c)/n\rceil)\) when \(c<n\), or \(\max(1,\lceil 10(c-1.35n)/n\rceil)\) when \(c>1.35n\); building and capacity discomforts are added. No building-distance mapping is available, so every non-preferred building has the same extra cost. More extreme capacity mismatches are excluded. The loader also accepts the earlier singular `preferred_building` column.

There are 110 distinct course time slots, giving 9,020 room-time resources; the observed course/resource ratio is about 0.026. Demand experiments use ratios from 0.01 to 0.10, sampling/repeating observed course templates with seed 42 to cover low through higher demand.

## Allocation methods

* **Baseline:** maximum-cardinality matching on hard edges only.
* **SNH-SB:** weighted matching and dummy agents select relaxations that preserve both guarantees even under partial compliance.
* **SNH-WB:** the paper's modified weights prevent baseline-guaranteed agents from being asked to relax; benefit to relaxers is guaranteed when all follow the recommendations.
* **WNH-WB:** the weaker weights optimize allocation size while guaranteeing both properties only when all agents comply.
  For each paper method, a maximum-cardinality matching then runs over hard edges and selected recommendations.
* **ILP:** binary edge variables maximize matched agents, with at-most-one assignment per agent/resource and a relaxation budget. The ILP does not impose participation guarantees; it is an upper bound under the same budget.

The pipeline validates edge eligibility, unique room assignments, budget compliance, and `Baseline <= SNH-SB <= SNH-WB <= WNH-WB <= ILP` for every data point. The current methods optimize matching size, not actual room preference satisfaction.

## Run tests

```bash
/Library/Frameworks/Python.framework/Versions/3.12/bin/python3 -m unittest discover -s tests -v
```

## Reports and presentation

The English milestone reports and class presentation are in `reports/`. Build the three page-limited PDFs and PowerPoint with Pandoc and Google Chrome installed:

```bash
/Library/Frameworks/Python.framework/Versions/3.12/bin/python3 reports/build_deliverables.py
```

The build checks the design report (maximum 3 pages), experiment analysis (maximum 4 pages), final report (maximum 2 pages), and that the presentation contains slides and embedded experiment figures. The team contribution split remains a placeholder for the authors to complete.

## Code structure

- [`src/models.py`](src/models.py) — allocation graph models.
- [`src/algorithms/baseline.py`](src/algorithms/baseline.py) — `BaselineMatcher`.
- [`src/algorithms/algorithm1.py`](src/algorithms/algorithm1.py) — project adapter for SNH-SB.
- [`src/algorithms/participation.py`](src/algorithms/participation.py) — paper adapters for SNH-WB and WNH-WB.
- [`src/algorithms/ilp.py`](src/algorithms/ilp.py) — budgeted ILP maximum matching.
- [`src/ariel_data.py`](src/ariel_data.py) — Ariel CSV graph builder and controlled demand generator.
- [`src/pipeline.py`](src/pipeline.py) — experiments, CSV export, validation, and saved figures.
- [`src/validator.py`](src/validator.py) — independent matching, recommendation, and budget validation.
- [`run_all.py`](run_all.py) — entry point for the Ariel experiments.
- [`tests/`](tests/) — unit tests.

See [`DESIGN.md`](DESIGN.md) for the model, worked example, and paper adaptation. The original topic proposal is preserved in [`PROPOSAL.md`](PROPOSAL.md).

## Paper implementation

The project implements the paper's weighted-matching and dummy-agent procedures for all three one-to-one participation guarantees in Ariel-specific adapters. The authors' public source is cited in [`DESIGN.md`](DESIGN.md), but is not bundled because its experimental pipeline and data loaders do not directly support the Ariel CSV format.
