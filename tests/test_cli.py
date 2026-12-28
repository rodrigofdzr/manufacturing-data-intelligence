"""The command as a user runs it: its files, its output and its exit codes."""

import csv
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROWS = """\
Timestamp,Machine ID,Product ID,Cycle Time,Production Status,Defect Count,Temperature
2026-01-01 08:00:00,MC-001,PRD-001,10.0,Completed,0,40.0
2026-01-01 08:01:00,MC-001,PRD-001,20.5,Completed,2,40.0
2026-01-01 08:02:00,MC-002,PRD-001,30.0,Completed,0,40.0
2026-01-01 08:03:00,MC-002,PRD-001,99.0,Downtime,0,40.0
2026-01-01 08:04:00,MC-002,PRD-001,,Completed,0,
"""


def run_mdi(*arguments: str | Path) -> subprocess.CompletedProcess[str]:
    command = Path(sys.executable).with_name("mdi")
    return subprocess.run([command, *arguments], capture_output=True, text=True, check=False)


def test_analyze_writes_both_files_and_prints_the_main_metrics(tmp_path: Path) -> None:
    source = tmp_path / "production.csv"
    source.write_text(ROWS, encoding="utf-8")
    output = tmp_path / "new" / "output"

    result = run_mdi("analyze", source, "--output-dir", output)

    assert (result.returncode, result.stderr) == (0, "")
    assert result.stdout.splitlines()[:10] == [
        "Total records:        5",
        "Invalid rows:         1",
        "Average cycle time:   20.17",
        "Total defects:        2",
        "Error rate:           20.00%",
        "Production count by machine (good parts):",
        "  MC-001: 1",
        "  MC-002: 1",
        "Parts: 3 total = 2 good + 1 defective",
        "",
    ]
    assert sorted(path.name for path in output.iterdir()) == ["results.json", "snapshot.json"]
    snapshot = json.loads((output / "snapshot.json").read_text(encoding="utf-8"))
    results = json.loads((output / "results.json").read_text(encoding="utf-8"))
    assert snapshot["machines"]["MC-001"]["cycle_time_sum"] == 30.5
    assert results["metrics"]["average_cycle_time"] == 20.17
    assert snapshot["metadata"] == results["metadata"]


def test_analyze_says_when_there_is_no_cycle_time_to_average(tmp_path: Path) -> None:
    source = tmp_path / "production.csv"
    source.write_text(ROWS.splitlines()[0] + "\n", encoding="utf-8")

    result = run_mdi("analyze", source, "--output-dir", tmp_path / "output")

    assert result.returncode == 0
    assert "Average cycle time:   none" in result.stdout


def test_analyze_explains_a_missing_file(tmp_path: Path) -> None:
    output = tmp_path / "output"

    result = run_mdi("analyze", tmp_path / "missing.csv", "--output-dir", output)

    assert result.returncode == 1
    assert "missing.csv" in result.stderr
    assert "Traceback" not in result.stderr
    assert not output.exists()


@pytest.mark.parametrize(
    ("file_name", "content", "message"),
    [
        ("production.csv", "", "error: The file is empty.\n"),
        ("production.json", "{}", "error: The file must be a JSON array of record objects.\n"),
        # The problem comes after a valid row, so some of the file has already been read.
        (
            "production.csv",
            f'{ROWS}"unclosed',
            "error: The file is not valid CSV from line 7. Check for a missing quote.\n",
        ),
        ("production.txt", ROWS, "error: Unsupported file type. Use a .csv or .json file.\n"),
    ],
)
def test_analyze_explains_a_file_it_cannot_use_and_writes_nothing(
    tmp_path: Path, file_name: str, content: str, message: str
) -> None:
    source = tmp_path / file_name
    source.write_text(content, encoding="utf-8")
    output = tmp_path / "output"

    result = run_mdi("analyze", source, "--output-dir", output)

    assert (result.returncode, result.stdout, result.stderr) == (1, "", message)
    assert not output.exists()


def test_analyze_accepts_json(tmp_path: Path) -> None:
    source = tmp_path / "production.json"
    source.write_text(json.dumps(list(csv.DictReader(ROWS.splitlines()))), encoding="utf-8")

    result = run_mdi("analyze", source, "--output-dir", tmp_path / "output")

    assert (result.returncode, result.stderr) == (0, "")
    assert "Total records:        5\nInvalid rows:         1\n" in result.stdout
