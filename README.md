# Facilitating Matches on Allocation Platforms

Some courses don't get a classroom, even when a small compromise (like a slightly bigger room) would solve it. This project picks **which courses to ask**, and checks what each method can promise them in return.

We implement the one-to-one methods from [Trabelsi et al. (2025)](https://arxiv.org/abs/2508.18325) and test them on Ariel University's course schedule.

**Team:** Hadas Raviv, Shaked Horesh

## Setup

You need Python 3.10 or later. From the project folder:

```bash
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
python -m pip install -r requirements.txt
```

## Run the small example

Five courses, five rooms, and a compromise budget of 50 (see the costs below). Takes a few seconds.

```bash
python -m data.small_example
```

It prints who got which room and saves a picture to `outputs/experiments/small_example_graph.png`. You should see **Baseline 3/5, SNH-SB 4/5, ILP 5/5**.

## Run all the experiments

```bash
python run_all.py
```

Takes about two minutes. Tables (CSV) and figures (PNG) are saved to `outputs/experiments/`:

| Experiment | What changes | Files |
|---|---|---|
| Budget | The total cost of compromises allowed | `budget_experiment.csv`, `figure1.png` |
| Demand | How many courses compete for rooms | `demand_experiment.csv`, `demand_summary.csv`, `figure2.png`, `figure3.png` |
| Compliance | How many of the asked courses agree | `compliance_experiment.csv`, `compliance_summary.csv`, `figure4.png` |

Random runs use seeds 42–51, so the allocation results are reproducible (runtimes vary by computer). For other options, run `python run_all.py --help`.

## Run the tests

```bash
python -m unittest discover -s tests
```

## What a compromise costs

For a course with n students in a room with c seats:

| Room | Cost |
|---|---|
| n ≤ c ≤ 1.35n | 0, fits with no compromise |
| Too small (c < n) | The percent of students without a seat, rounded up (32 students, 30 seats: 7) |
| Too big (1.35n < c ≤ 2n) | One per seat beyond 1.35n, rounded up (30 students, 50 seats: 10) |
| More than 2n seats | Not allowed |
| Not a building the lecturer asked for | +1 |

The budget β is the total cost of the compromises the facilitator suggests.

## The methods

| Method | In short |
|---|---|
| **Baseline** | No compromises |
| **SNH-SB** | Promises hold even if some courses refuse |
| **SNH-WB** | Courses that already had a guaranteed room stay safe; those that compromise are guaranteed one only if everyone agrees |
| **WNH-WB** | Promises hold only if everyone agrees |
| **ILP** | Most matches possible within the budget, no promises |

## Where things are

- `src/algorithms/`: the matching methods
- `src/ariel_data.py`: loads the data and builds the graph
- `src/compliance.py`: the compliance experiment
- `src/validator.py`: checks every solution
- `src/pipeline.py`: runs the experiments and saves the results
- `data/`: the Ariel data and the small example
- `tests/`: automated tests
- `reports/DESIGN.md`: the full model and design details
