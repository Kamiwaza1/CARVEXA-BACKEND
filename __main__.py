"""Command-line entry point for the car price estimator project."""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parent


def build_parser() -> argparse.ArgumentParser:
	parser = argparse.ArgumentParser(
		description="Run the car price estimator workflow."
	)
	parser.add_argument(
		"command",
		nargs="?",
		choices=("parse", "train", "pipeline", "scrape-api", "scrape"),
		default="pipeline",
		help="workflow command to run (default: pipeline)",
	)
	return parser


def main(arguments: list[str] | None = None) -> int:
	args = build_parser().parse_args(arguments)

	try:
		completed = subprocess.run(
			["make", args.command],
			cwd=PROJECT_ROOT,
			check=False,
		)
	except OSError as error:
		print(f"Unable to run make: {error}", file=sys.stderr)
		return 1

	return completed.returncode


if __name__ == "__main__":
	raise SystemExit(main())
