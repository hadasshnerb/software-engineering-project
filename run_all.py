"""Run the Ariel course-allocation experiments."""

import argparse
import json
import logging
from pathlib import Path

from src.pipeline import run_pipeline


def main(arguments: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    parser = argparse.ArgumentParser(
        description="Run allocation experiments on the Ariel course data"
    )
    parser.add_argument(
        "--courses",
        type=Path,
        default=Path("data/processed/courses.csv"),
        help="Ariel course schedule CSV",
    )
    parser.add_argument(
        "--rooms",
        type=Path,
        default=Path("data/processed/rooms.csv"),
        help="Ariel room inventory CSV",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path("outputs/experiments"),
        help="Directory for CSV summaries, figures, and run summary",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=42,
        help="Random seed for reproducible demand generation",
    )
    options = parser.parse_args(arguments)

    summary = run_pipeline(
        options.courses,
        options.rooms,
        options.output_dir,
        seed=options.seed,
    )
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
