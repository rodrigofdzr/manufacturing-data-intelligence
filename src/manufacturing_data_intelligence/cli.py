"""The `mdi` command: analyze a file and save its figures."""

import argparse
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from manufacturing_data_intelligence.core.file_errors import (
    UnsupportedFileTypeError,
    UnusableFileError,
)
from manufacturing_data_intelligence.core.ingestion import analyze_file
from manufacturing_data_intelligence.core.json_files import write_json
from manufacturing_data_intelligence.core.report import build_results_report


def main() -> int:
    arguments = _parse_arguments()
    try:
        _analyze(arguments.source, arguments.output_dir)
    except (OSError, UnusableFileError, UnsupportedFileTypeError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    return 0


def _parse_arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="mdi", description=__doc__)
    commands = parser.add_subparsers(required=True)
    analyze = commands.add_parser(
        "analyze", help="analyze a CSV or JSON file of production records"
    )
    analyze.add_argument("source", type=Path, help="the CSV or JSON file to read")
    analyze.add_argument(
        "--output-dir",
        type=Path,
        default=Path("output"),
        help="where to write snapshot.json and results.json (default: %(default)s)",
    )
    return parser.parse_args()


def _analyze(source: Path, output_dir: Path) -> None:
    with source.open("rb") as file:
        snapshot = analyze_file(
            file, source.name, generated_at=datetime.now(UTC).replace(microsecond=0)
        )
    report = build_results_report(snapshot)

    output_dir.mkdir(parents=True, exist_ok=True)
    snapshot_file = output_dir / "snapshot.json"
    results_file = output_dir / "results.json"
    write_json(snapshot_file, snapshot.to_dict())
    write_json(results_file, report)

    _print_report(report)
    print(f"\nSaved {snapshot_file} and {results_file}")


def _print_report(report: dict[str, Any]) -> None:
    metrics = report["metrics"]
    parts = report["parts"]
    average = metrics["average_cycle_time"]
    print(f"Total records:        {metrics['total_records']}")
    print(f"Invalid rows:         {report['data_quality']['invalid_records']}")
    print(f"Average cycle time:   {'none' if average is None else f'{average:.2f}'}")
    print(f"Total defects:        {metrics['total_defects']}")
    print(f"Error rate:           {metrics['error_rate_percentage']:.2f}%")
    print("Production count by machine (good parts):")
    for machine_id, count in metrics["production_count_by_machine"].items():
        print(f"  {machine_id}: {count}")
    print(
        f"Parts: {parts['total_parts']} total = "
        f"{parts['good_parts']} good + {parts['defective_parts']} defective"
    )
